"""Durable, feature-scoped JSON checkpoints for the delivery pipeline."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

SCHEMA_VERSION = 1
STATE_FILENAME = "pipeline-state.json"
VALID_STATUSES = {
    "pending",
    "in_progress",
    "waiting_for_human",
    "blocked",
    "failed",
    "completed",
}
VALID_HUMAN_ACTIONS = {"input", "decision", "approval"}
FEATURE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
MAX_SUMMARY_LENGTH = 2000
MAX_REVIEW_ROUNDS = 3
RESERVED_WORKSPACE_NAMES = {"shared", "features", "decisions", "rules", "tests"}
LOCK_TIMEOUT_SECONDS = 10.0
_PROCESS_LOCK = threading.RLock()
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_ROOT = REPOSITORY_ROOT / "pipeline"
DEFAULT_STAGE_REGISTRY = PIPELINE_ROOT / "stages.json"


class PipelineStateError(ValueError):
    """Raised when a pipeline-state operation is invalid or unsafe."""


class ConcurrentUpdateError(PipelineStateError):
    """Raised when a caller attempts to update a stale state revision."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _required_text(value: Any, label: str, max_length: int = MAX_SUMMARY_LENGTH) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PipelineStateError(f"{label} must be non-empty text.")
    value = value.strip()
    if len(value) > max_length:
        raise PipelineStateError(f"{label} must not exceed {max_length} characters.")
    return value


def _repo_relative_path(value: str | Path, root: Path, label: str) -> str:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        relative = candidate.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise PipelineStateError(f"{label} must be inside the repository.") from error
    return relative.as_posix()


def _pipeline_workspace(value: str | Path, root: Path) -> tuple[Path, str]:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    pipeline_root = (root / "pipeline").resolve()
    try:
        relative = resolved.relative_to(pipeline_root)
    except ValueError as error:
        raise PipelineStateError("Feature workspace must be inside the repository pipeline directory.") from error
    if not relative.parts:
        raise PipelineStateError("Feature workspace cannot be the pipeline directory itself.")
    if len(relative.parts) != 1:
        raise PipelineStateError(
            "Feature workspace must be exactly one level under pipeline/ (pipeline/<feature-id>)."
        )
    name = relative.parts[0]
    if name in RESERVED_WORKSPACE_NAMES or name.startswith((".", "_")):
        raise PipelineStateError(f"'{name}' is reserved and cannot be a feature workspace.")
    return resolved, resolved.relative_to(root.resolve()).as_posix()


def _validate_max_review_rounds(value: Any, stage_id: str) -> int:
    if type(value) is not int or not 1 <= value <= MAX_REVIEW_ROUNDS:
        raise PipelineStateError(
            f"maxReviewRounds for stage '{stage_id}' must be an integer from 1 to {MAX_REVIEW_ROUNDS}."
        )
    return value


def _validate_stage_definitions(stages: Any) -> list[dict[str, Any]]:
    if not isinstance(stages, list) or not stages:
        raise PipelineStateError("Stage registry must contain a non-empty stages array.")

    normalized: list[dict[str, Any]] = []
    ids: set[str] = set()
    for raw in stages:
        if not isinstance(raw, dict):
            raise PipelineStateError("Every stage definition must be an object.")
        stage_id = _required_text(raw.get("id"), "Stage id", 128)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", stage_id):
            raise PipelineStateError(f"Invalid stage id '{stage_id}'.")
        if stage_id in ids:
            raise PipelineStateError(f"Duplicate stage id '{stage_id}'.")
        ids.add(stage_id)
        owner = _required_text(raw.get("owner"), f"Owner for stage '{stage_id}'", 128)
        dependencies = raw.get("dependsOn", [])
        if not isinstance(dependencies, list) or any(
            not isinstance(item, str) or not item for item in dependencies
        ):
            raise PipelineStateError(f"Dependencies for stage '{stage_id}' must be an array of stage ids.")
        if len(set(dependencies)) != len(dependencies):
            raise PipelineStateError(f"Stage '{stage_id}' has duplicate dependencies.")
        approval_required = raw.get("approvalRequired", False)
        if not isinstance(approval_required, bool):
            raise PipelineStateError(f"approvalRequired for stage '{stage_id}' must be a boolean.")
        participants = raw.get("participants", [])
        if not isinstance(participants, list) or any(
            not isinstance(item, str) or not item.strip() for item in participants
        ):
            raise PipelineStateError(f"Participants for stage '{stage_id}' must be an array of names.")
        definition = {
            "id": stage_id,
            "owner": owner,
            "participants": [item.strip() for item in participants],
            "dependsOn": dependencies,
            "approvalRequired": approval_required,
        }
        if "maxReviewRounds" in raw:
            definition["maxReviewRounds"] = _validate_max_review_rounds(raw["maxReviewRounds"], stage_id)
        normalized.append(definition)

    _validate_dependency_graph(normalized)
    return normalized


def _validate_dependency_graph(stages: list[dict[str, Any]]) -> None:
    ids = {stage["id"] for stage in stages}
    for stage in stages:
        for dependency in stage["dependsOn"]:
            if dependency not in ids:
                raise PipelineStateError(
                    f"Stage '{stage['id']}' depends on unknown stage '{dependency}'."
                )
            if dependency == stage["id"]:
                raise PipelineStateError(f"Stage '{stage['id']}' cannot depend on itself.")

    visited: set[str] = set()
    visiting: set[str] = set()
    dependencies = {stage["id"]: stage["dependsOn"] for stage in stages}

    def visit(stage_id: str) -> None:
        if stage_id in visiting:
            raise PipelineStateError("Stage dependencies contain a cycle.")
        if stage_id in visited:
            return
        visiting.add(stage_id)
        for dependency in dependencies[stage_id]:
            visit(dependency)
        visiting.remove(stage_id)
        visited.add(stage_id)

    for stage_id in dependencies:
        visit(stage_id)


def load_stage_registry(path: str | Path = DEFAULT_STAGE_REGISTRY) -> list[dict[str, Any]]:
    registry_path = Path(path)
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PipelineStateError(f"Cannot load stage registry '{registry_path}': {error}") from error
    if not isinstance(registry, dict) or registry.get("schemaVersion") != 1:
        raise PipelineStateError("Stage registry has an unsupported or missing schemaVersion.")
    return _validate_stage_definitions(registry.get("stages"))


def _validate_timestamp(value: Any, label: str, optional: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, str) or "T" not in value:
        raise PipelineStateError(f"{label} must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise PipelineStateError(f"{label} must be an ISO-8601 timestamp.") from error
    if parsed.tzinfo is None:
        raise PipelineStateError(f"{label} must include a timezone.")


def _require_fields(record: dict[str, Any], fields: tuple[str, ...], label: str) -> None:
    missing = [field for field in fields if field not in record]
    if missing:
        raise PipelineStateError(f"{label} is missing required fields: {', '.join(missing)}.")


def _validate_error(value: Any, label: str) -> None:
    if value is None:
        return
    if not isinstance(value, dict):
        raise PipelineStateError(f"{label} must be an object or null.")
    _require_fields(value, ("code", "message", "retryable", "recordedAt"), label)
    _required_text(value.get("code"), f"{label} code", 128)
    _required_text(value.get("message"), f"{label} message")
    if not isinstance(value.get("retryable"), bool):
        raise PipelineStateError(f"{label} retryable must be a boolean.")
    _validate_timestamp(value.get("recordedAt"), f"{label} recordedAt")


def validate_state(state: Any) -> None:
    if not isinstance(state, dict):
        raise PipelineStateError("Pipeline state must be a JSON object.")
    _require_fields(
        state,
        (
            "schemaVersion",
            "revision",
            "runId",
            "featureId",
            "specPath",
            "workspacePath",
            "status",
            "activeStageId",
            "blockedReason",
            "pendingHumanAction",
            "lastError",
            "stages",
            "handoffs",
            "events",
            "humanResponses",
            "createdAt",
            "updatedAt",
        ),
        "Pipeline state",
    )
    if type(state.get("schemaVersion")) is not int or state["schemaVersion"] != SCHEMA_VERSION:
        raise PipelineStateError(
            f"Unsupported pipeline state schemaVersion {state.get('schemaVersion')!r}."
        )
    if type(state.get("revision")) is not int or state["revision"] < 0:
        raise PipelineStateError("Pipeline state revision must be a non-negative integer.")
    if not isinstance(state.get("runId"), str) or not state["runId"]:
        raise PipelineStateError("Pipeline state requires a runId.")
    try:
        uuid.UUID(state["runId"])
    except ValueError as error:
        raise PipelineStateError("Pipeline state runId must be a UUID.") from error
    feature_id = state.get("featureId")
    if not isinstance(feature_id, str) or not FEATURE_ID_PATTERN.fullmatch(feature_id):
        raise PipelineStateError("Pipeline state requires a valid featureId.")
    for field in ("specPath", "workspacePath"):
        if not isinstance(state.get(field), str) or not state[field]:
            raise PipelineStateError(f"Pipeline state requires {field}.")
        if Path(state[field]).is_absolute() or ".." in Path(state[field]).parts:
            raise PipelineStateError(f"{field} must be a safe repository-relative path.")
    if state.get("blockedReason") is not None and not isinstance(state["blockedReason"], str):
        raise PipelineStateError("blockedReason must be text or null.")
    _validate_error(state.get("lastError"), "lastError")
    _validate_timestamp(state.get("createdAt"), "createdAt")
    _validate_timestamp(state.get("updatedAt"), "updatedAt")
    if not state["workspacePath"].startswith("pipeline/"):
        raise PipelineStateError("workspacePath must be inside pipeline/.")
    if state.get("status") not in VALID_STATUSES:
        raise PipelineStateError(f"Invalid pipeline status {state.get('status')!r}.")
    if not isinstance(state.get("stages"), list) or not state["stages"]:
        raise PipelineStateError("Pipeline state must contain at least one stage.")

    stage_defs: list[dict[str, Any]] = []
    stage_ids: set[str] = set()
    for stage in state["stages"]:
        if not isinstance(stage, dict):
            raise PipelineStateError("Every pipeline stage must be an object.")
        _require_fields(
            stage,
            (
                "id",
                "owner",
                "participants",
                "dependsOn",
                "approvalRequired",
                "status",
                "approvalStatus",
                "approvalEvidence",
                "approvalRecordedAt",
                "summary",
                "inputArtifacts",
                "outputArtifacts",
                "attempts",
                "reviewRound",
                "blockedReason",
                "error",
            ),
            "Pipeline stage",
        )
        stage_id = stage.get("id")
        if not isinstance(stage_id, str) or not stage_id or stage_id in stage_ids:
            raise PipelineStateError("Pipeline stage ids must be unique non-empty strings.")
        stage_ids.add(stage_id)
        if not isinstance(stage.get("owner"), str) or not stage["owner"]:
            raise PipelineStateError(f"Stage '{stage_id}' requires an owner.")
        if not isinstance(stage.get("participants"), list) or not all(
            isinstance(item, str) for item in stage["participants"]
        ):
            raise PipelineStateError(f"Stage '{stage_id}' participants must be text values.")
        if not isinstance(stage.get("dependsOn"), list) or not all(
            isinstance(item, str) for item in stage["dependsOn"]
        ):
            raise PipelineStateError(f"Stage '{stage_id}' dependencies must be text values.")
        stage_defs.append(
            {
                "id": stage_id,
                "owner": stage.get("owner"),
                "participants": stage.get("participants", []),
                "dependsOn": stage.get("dependsOn", []),
                "approvalRequired": stage.get("approvalRequired"),
            }
        )
        if stage.get("status") not in VALID_STATUSES:
            raise PipelineStateError(f"Invalid status for stage '{stage_id}'.")
        if not isinstance(stage.get("attempts"), list):
            raise PipelineStateError(f"Stage '{stage_id}' attempts must be an array.")
        if not isinstance(stage.get("inputArtifacts"), list) or not isinstance(
            stage.get("outputArtifacts"), list
        ):
            raise PipelineStateError(f"Stage '{stage_id}' artifacts must be arrays.")
        if type(stage.get("reviewRound")) is not int or stage["reviewRound"] < 0:
            raise PipelineStateError(f"Stage '{stage_id}' reviewRound must be non-negative.")
        if "maxReviewRounds" in stage:
            _validate_max_review_rounds(stage["maxReviewRounds"], stage_id)
        for field in ("inputArtifacts", "outputArtifacts"):
            if not all(isinstance(item, str) and item for item in stage[field]):
                raise PipelineStateError(f"Stage '{stage_id}' {field} must contain text paths.")
        if stage.get("summary") is not None and not isinstance(stage["summary"], str):
            raise PipelineStateError(f"Stage '{stage_id}' summary must be text or null.")
        if stage.get("blockedReason") is not None and not isinstance(stage["blockedReason"], str):
            raise PipelineStateError(f"Stage '{stage_id}' blockedReason must be text or null.")
        if stage.get("approvalEvidence") is not None and not isinstance(
            stage["approvalEvidence"], str
        ):
            raise PipelineStateError(f"Stage '{stage_id}' approvalEvidence must be text or null.")
        _validate_timestamp(
            stage.get("approvalRecordedAt"), f"Stage '{stage_id}' approvalRecordedAt", optional=True
        )
        _validate_error(stage.get("error"), f"Stage '{stage_id}' error")
        if not isinstance(stage.get("approvalRequired"), bool):
            raise PipelineStateError(f"Stage '{stage_id}' approvalRequired must be a boolean.")
        if stage.get("approvalStatus") not in {"not_required", "pending", "approved", "rejected"}:
            raise PipelineStateError(f"Invalid approval status for stage '{stage_id}'.")
        if stage["approvalRequired"] and stage["approvalStatus"] == "not_required":
            raise PipelineStateError(f"Stage '{stage_id}' cannot skip its required approval.")
        if not stage["approvalRequired"] and stage["approvalStatus"] != "not_required":
            raise PipelineStateError(f"Stage '{stage_id}' has unexpected approval status.")
        if stage["status"] == "completed" and stage["approvalRequired"] and stage["approvalStatus"] != "approved":
            raise PipelineStateError(f"Gated stage '{stage_id}' cannot complete without approval.")
        attempts = stage["attempts"]
        for index, attempt in enumerate(attempts, start=1):
            if isinstance(attempt, dict):
                _require_fields(
                    attempt,
                    ("number", "status", "startedAt", "finishedAt", "error"),
                    f"Stage '{stage_id}' attempt",
                )
            if (
                not isinstance(attempt, dict)
                or type(attempt.get("number")) is not int
                or attempt.get("number") != index
                or attempt.get("status")
                not in {"in_progress", "completed", "blocked", "failed"}
            ):
                raise PipelineStateError(f"Stage '{stage_id}' has invalid attempt history.")
            _validate_timestamp(attempt.get("startedAt"), f"Stage '{stage_id}' attempt startedAt")
            _validate_timestamp(
                attempt.get("finishedAt"),
                f"Stage '{stage_id}' attempt finishedAt",
                optional=True,
            )
            _validate_error(attempt.get("error"), f"Stage '{stage_id}' attempt error")
        if stage["status"] in {"in_progress", "failed", "completed"} and not attempts:
            raise PipelineStateError(f"Stage '{stage_id}' requires an attempt for its current status.")
        if attempts:
            expected_attempt_status = {
                "in_progress": "in_progress",
                "failed": "failed",
                "completed": "completed",
            }.get(stage["status"])
            if expected_attempt_status and attempts[-1]["status"] != expected_attempt_status:
                raise PipelineStateError(f"Stage '{stage_id}' status does not match its latest attempt.")
            if stage["status"] == "blocked" and attempts[-1]["status"] not in {"blocked", "completed"}:
                raise PipelineStateError(f"Blocked stage '{stage_id}' has an invalid latest attempt.")

    _validate_dependency_graph(stage_defs)
    stage_by_id = {stage["id"]: stage for stage in state["stages"]}
    active_stage_id = state.get("activeStageId")
    if active_stage_id is not None and active_stage_id not in stage_by_id:
        raise PipelineStateError("activeStageId must refer to a registered stage.")

    pending_action = state.get("pendingHumanAction")
    if state["status"] == "waiting_for_human":
        if not isinstance(pending_action, dict):
            raise PipelineStateError("A waiting pipeline must contain pendingHumanAction.")
        _require_fields(
            pending_action,
            ("actionId", "type", "stageId", "question", "context", "requestedAt"),
            "Pending human action",
        )
        if pending_action.get("type") not in VALID_HUMAN_ACTIONS:
            raise PipelineStateError("Pending human action has an invalid type.")
        try:
            uuid.UUID(pending_action.get("actionId", ""))
        except (ValueError, AttributeError) as error:
            raise PipelineStateError("Pending human action actionId must be a UUID.") from error
        _required_text(pending_action.get("question"), "Pending human action question")
        if not isinstance(pending_action.get("context"), str):
            raise PipelineStateError("Pending human action context must be text.")
        _validate_timestamp(pending_action.get("requestedAt"), "Pending human action requestedAt")
        stage = stage_by_id.get(pending_action.get("stageId"))
        if stage is None or stage["status"] != "waiting_for_human":
            raise PipelineStateError("Pending human action must refer to a waiting stage.")
        if active_stage_id != stage["id"]:
            raise PipelineStateError("activeStageId must match the waiting stage.")
        if pending_action["type"] == "approval" and (
            not stage["approvalRequired"] or stage["approvalStatus"] != "pending"
        ):
            raise PipelineStateError("Approval action must match a pending required approval.")
    elif pending_action is not None:
        raise PipelineStateError("Only a waiting pipeline may contain pendingHumanAction.")

    if state["status"] == "completed" and (
        active_stage_id is not None
        or any(stage["status"] != "completed" for stage in state["stages"])
    ):
        raise PipelineStateError("Completed pipeline must have every stage completed.")
    if state["status"] == "failed":
        stage = stage_by_id.get(active_stage_id)
        if stage is None or stage["status"] != "failed":
            raise PipelineStateError("Failed pipeline must identify its failed active stage.")
    if state["status"] == "blocked":
        stage = stage_by_id.get(active_stage_id)
        if stage is None or stage["status"] != "blocked":
            raise PipelineStateError("Blocked pipeline must identify its blocked active stage.")
    if state["status"] == "pending" and (
        active_stage_id is not None
        or any(stage["status"] != "pending" for stage in state["stages"])
    ):
        raise PipelineStateError("Pending pipeline cannot contain a started stage.")
    if any(not isinstance(state.get(field), list) for field in ("handoffs", "events", "humanResponses")):
        raise PipelineStateError("Pipeline handoffs, events, and humanResponses must be arrays.")
    for event in state["events"]:
        if not isinstance(event, dict):
            raise PipelineStateError("Every pipeline event must be an object.")
        _require_fields(
            event, ("eventId", "type", "stageId", "summary", "createdAt"), "Pipeline event"
        )
        try:
            uuid.UUID(event.get("eventId", ""))
        except (ValueError, AttributeError) as error:
            raise PipelineStateError("Pipeline event eventId must be a UUID.") from error
        _required_text(event.get("type"), "Pipeline event type", 128)
        _required_text(event.get("summary"), "Pipeline event summary")
        if event.get("stageId") is not None and event["stageId"] not in stage_by_id:
            raise PipelineStateError("Pipeline event stageId must refer to a registered stage.")
        _validate_timestamp(event.get("createdAt"), "Pipeline event createdAt")
    for handoff in state["handoffs"]:
        if not isinstance(handoff, dict):
            raise PipelineStateError("Every pipeline handoff must be an object.")
        _require_fields(
            handoff,
            (
                "fromStageId",
                "toStageId",
                "owner",
                "status",
                "inputArtifacts",
                "summary",
                "createdAt",
            ),
            "Pipeline handoff",
        )
        if handoff.get("fromStageId") not in stage_by_id or handoff.get("toStageId") not in stage_by_id:
            raise PipelineStateError("Pipeline handoff stages must refer to registered stages.")
        _required_text(handoff.get("owner"), "Pipeline handoff owner")
        _required_text(handoff.get("summary"), "Pipeline handoff summary")
        if handoff.get("status") != "ready":
            raise PipelineStateError("Pipeline handoff status must be ready.")
        if not isinstance(handoff.get("inputArtifacts"), list) or not all(
            isinstance(item, str) and item for item in handoff["inputArtifacts"]
        ):
            raise PipelineStateError("Pipeline handoff artifacts must be text paths.")
        _validate_timestamp(handoff.get("createdAt"), "Pipeline handoff createdAt")
    for response in state["humanResponses"]:
        if not isinstance(response, dict):
            raise PipelineStateError("Every human response must be an object.")
        _require_fields(
            response,
            (
                "actionId",
                "stageId",
                "actionType",
                "response",
                "decision",
                "responder",
                "recordedAt",
            ),
            "Human response",
        )
        try:
            uuid.UUID(response.get("actionId", ""))
        except (ValueError, AttributeError) as error:
            raise PipelineStateError("Human response actionId must be a UUID.") from error
        if response.get("stageId") not in stage_by_id:
            raise PipelineStateError("Human response stageId must refer to a registered stage.")
        if response.get("actionType") not in VALID_HUMAN_ACTIONS:
            raise PipelineStateError("Human response actionType is invalid.")
        _required_text(response.get("response"), "Human response")
        _required_text(response.get("responder"), "Human responder")
        decision = response.get("decision")
        if decision is not None and decision not in {"approved", "rejected"}:
            raise PipelineStateError("Human response decision must be approved, rejected, or null.")
        if response["actionType"] != "approval" and decision is not None:
            raise PipelineStateError("Only an approval response may include a decision.")
        _validate_timestamp(response.get("recordedAt"), "Human response recordedAt")


def _append_event(
    state: dict[str, Any], event_type: str, stage_id: str | None, summary: str
) -> None:
    state["events"].append(
        {
            "eventId": str(uuid.uuid4()),
            "type": event_type,
            "stageId": stage_id,
            "summary": summary,
            "createdAt": _now(),
        }
    )


@contextmanager
def _exclusive_lock(lock_path: Path) -> Iterator[None]:
    with _PROCESS_LOCK:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+b") as lock_file:
            if os.name == "nt":
                import msvcrt

                lock_file.seek(0, os.SEEK_END)
                if lock_file.tell() == 0:
                    lock_file.write(b"\0")
                    lock_file.flush()
                deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
                while True:
                    lock_file.seek(0)
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError as error:
                        if time.monotonic() >= deadline:
                            raise PipelineStateError(
                                "Timed out waiting for the pipeline state lock."
                            ) from error
                        time.sleep(0.05)
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


class PipelineStateStore:
    def __init__(self, repository_root: str | Path = REPOSITORY_ROOT):
        self.repository_root = Path(repository_root).resolve()
        self.pipeline_root = (self.repository_root / "pipeline").resolve()

    def state_path(self, workspace: str | Path) -> Path:
        workspace_path, _ = _pipeline_workspace(workspace, self.repository_root)
        return workspace_path / STATE_FILENAME

    def initialize(
        self,
        feature_id: str,
        spec_path: str | Path,
        workspace: str | Path,
        stage_definitions: list[dict[str, Any]],
    ) -> Path:
        if not isinstance(feature_id, str) or not FEATURE_ID_PATTERN.fullmatch(feature_id):
            raise PipelineStateError("featureId must use letters, digits, dot, underscore, or hyphen.")
        spec_relative = _repo_relative_path(spec_path, self.repository_root, "specPath")
        workspace_path, workspace_relative = _pipeline_workspace(workspace, self.repository_root)
        spec_parts = Path(spec_relative).parts
        if len(spec_parts) != 3 or spec_parts[:2] != ("pipeline", "features") or not spec_relative.endswith(".md"):
            raise PipelineStateError("specPath must be pipeline/features/<feature-id>.md.")
        if Path(spec_relative).stem != feature_id:
            raise PipelineStateError(
                f"The spec file name must match the feature id ('{feature_id}.md'), so one feature owns one spec and one workspace."
            )
        # The spec may be planned: the requirements stage creates it, and complete-stage requires it on disk.
        if workspace_path.name != feature_id:
            raise PipelineStateError(f"The workspace must be pipeline/{feature_id}.")
        stages = _validate_stage_definitions(stage_definitions)
        now = _now()
        state = {
            "schemaVersion": SCHEMA_VERSION,
            "revision": 0,
            "runId": str(uuid.uuid4()),
            "featureId": feature_id,
            "specPath": spec_relative,
            "workspacePath": workspace_relative,
            "status": "pending",
            "activeStageId": None,
            "blockedReason": None,
            "pendingHumanAction": None,
            "lastError": None,
            "stages": [
                {
                    **stage,
                    "status": "pending",
                    "approvalStatus": "pending" if stage["approvalRequired"] else "not_required",
                    "approvalEvidence": None,
                    "approvalRecordedAt": None,
                    "summary": None,
                    "inputArtifacts": [],
                    "outputArtifacts": [],
                    "attempts": [],
                    "reviewRound": 0,
                    "blockedReason": None,
                    "error": None,
                }
                for stage in stages
            ],
            "handoffs": [],
            "events": [],
            "humanResponses": [],
            "createdAt": now,
            "updatedAt": now,
        }
        _append_event(state, "run_initialized", None, f"Initialized run for feature {feature_id}.")
        validate_state(state)
        state_path = workspace_path / STATE_FILENAME
        state_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = state_path.with_name(f".{STATE_FILENAME}.lock")
        with _exclusive_lock(lock_path):
            if state_path.exists():
                raise PipelineStateError(
                    f"Pipeline state already exists at {state_path}; inspect or explicitly archive it before starting a new run."
                )
            self._atomic_write(state_path, state)
        return state_path

    def load(self, state_path: str | Path) -> dict[str, Any]:
        path = Path(state_path)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise PipelineStateError(
                f"Pipeline state at {path} is malformed JSON; it was left unchanged for recovery."
            ) from error
        except OSError as error:
            raise PipelineStateError(f"Cannot read pipeline state at {path}: {error}") from error
        validate_state(state)
        expected_path = self.repository_root / Path(state["workspacePath"]) / STATE_FILENAME
        if path.resolve() != expected_path.resolve():
            raise PipelineStateError(
                f"State file path does not match its workspacePath ({state['workspacePath']})."
            )
        return state

    def find(
        self,
        feature_id: str,
        workspace: str | Path | None = None,
        run_id: str | None = None,
    ) -> tuple[Path, dict[str, Any]]:
        if workspace is not None:
            candidates = [self.state_path(workspace)]
        else:
            candidates = sorted(self.pipeline_root.rglob(STATE_FILENAME))
        matches: list[tuple[Path, dict[str, Any]]] = []
        for path in candidates:
            if not path.is_file():
                continue
            if workspace is None:
                try:
                    summary = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as error:
                    raise PipelineStateError(
                        f"Cannot safely search feature state because '{path}' is unreadable or malformed."
                    ) from error
                if not isinstance(summary, dict) or summary.get("featureId") != feature_id:
                    continue
            state = self.load(path)
            if state["featureId"] == feature_id and (run_id is None or state["runId"] == run_id):
                matches.append((path, state))
        if not matches:
            raise PipelineStateError(f"No pipeline state found for feature '{feature_id}'.")
        if len(matches) > 1:
            locations = ", ".join(str(path) for path, _ in matches)
            raise PipelineStateError(
                f"Feature '{feature_id}' has multiple runs ({locations}); specify --run-id or --workspace."
            )
        return matches[0]

    def start_stage(
        self, state_path: str | Path, stage_id: str, input_artifacts: list[str] | None = None
    ) -> dict[str, Any]:
        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            self._ensure_runnable(state, stage)
            if stage["status"] != "pending":
                raise PipelineStateError(f"Stage '{stage_id}' is not pending.")
            if any(
                self._stage(state, dependency)["status"] != "completed"
                for dependency in stage["dependsOn"]
            ):
                raise PipelineStateError(f"Stage '{stage_id}' has incomplete prerequisites.")
            inherited = [
                artifact
                for dependency in stage["dependsOn"]
                for artifact in self._stage(state, dependency)["outputArtifacts"]
            ]
            stage["inputArtifacts"] = list(dict.fromkeys(inherited + self._artifacts(input_artifacts or [])))
            attempt = len(stage["attempts"]) + 1
            stage["attempts"].append(
                {
                    "number": attempt,
                    "status": "in_progress",
                    "startedAt": _now(),
                    "finishedAt": None,
                    "error": None,
                }
            )
            stage["status"] = "in_progress"
            stage["blockedReason"] = None
            stage["error"] = None
            state["status"] = "in_progress"
            state["activeStageId"] = stage_id
            state["blockedReason"] = None
            state["lastError"] = None
            _append_event(state, "stage_started", stage_id, f"Started attempt {attempt}.")

        return self._update(state_path, mutate)

    def complete_stage(
        self,
        state_path: str | Path,
        stage_id: str,
        summary: str,
        output_artifacts: list[str] | None = None,
    ) -> dict[str, Any]:
        summary = _required_text(summary, "Stage summary")
        artifacts = self._artifacts(output_artifacts or [], require_exists=True)

        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] != "in_progress" or state["activeStageId"] != stage_id:
                raise PipelineStateError(f"Stage '{stage_id}' is not the active in-progress stage.")
            if not stage["dependsOn"] and not (self.repository_root / Path(state["specPath"])).is_file():
                raise PipelineStateError(
                    f"Stage '{stage_id}' cannot complete until the feature specification exists: {state['specPath']}"
                )
            attempt = self._current_attempt(stage)
            attempt["status"] = "completed"
            attempt["finishedAt"] = _now()
            stage["summary"] = summary
            stage["outputArtifacts"] = artifacts
            stage["error"] = None
            if stage["approvalRequired"]:
                stage["status"] = "waiting_for_human"
                stage["approvalStatus"] = "pending"
                state["status"] = "waiting_for_human"
                state["pendingHumanAction"] = self._human_request(
                    "approval",
                    stage_id,
                    f"Approve the completed '{stage_id}' stage?",
                    f"{summary} Artifacts: {', '.join(artifacts) or '(none)'}",
                )
                _append_event(state, "approval_requested", stage_id, "Stage output is awaiting human approval.")
            else:
                stage["status"] = "completed"
                state["status"] = "completed" if self._all_completed(state) else "in_progress"
                state["activeStageId"] = None
                if state["status"] == "in_progress":
                    self._create_handoffs(state, stage)
                _append_event(state, "stage_completed", stage_id, summary)

        return self._update(state_path, mutate)

    def request_human(
        self,
        state_path: str | Path,
        stage_id: str,
        action_type: str,
        question: str,
        context: str = "",
    ) -> dict[str, Any]:
        if action_type not in {"input", "decision"}:
            raise PipelineStateError("Use stage completion to request approval; input/decision are valid here.")
        question = _required_text(question, "Human question")
        if context:
            context = _required_text(context, "Human request context")

        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] != "in_progress" or state["activeStageId"] != stage_id:
                raise PipelineStateError("Human input can only be requested by the active stage.")
            state["pendingHumanAction"] = self._human_request(
                action_type, stage_id, question, context
            )
            stage["status"] = "waiting_for_human"
            state["status"] = "waiting_for_human"
            _append_event(state, "human_input_requested", stage_id, question)

        return self._update(state_path, mutate)

    def respond_human(
        self,
        state_path: str | Path,
        action_id: str,
        response: str,
        responder: str = "human",
        decision: str | None = None,
    ) -> dict[str, Any]:
        response = _required_text(response, "Human response")
        responder = _required_text(responder, "Responder", 128)
        if decision not in (None, "approved", "rejected"):
            raise PipelineStateError("Human approval decision must be 'approved' or 'rejected'.")

        def mutate(state: dict[str, Any]) -> None:
            request = state.get("pendingHumanAction")
            if not isinstance(request, dict) or request.get("actionId") != action_id:
                raise PipelineStateError("No matching pending human action exists.")
            stage = self._stage(state, request["stageId"])
            if request["type"] == "approval":
                if decision not in {"approved", "rejected"}:
                    raise PipelineStateError("An approval response must explicitly approve or reject.")
                if not stage["approvalRequired"] or stage["status"] != "waiting_for_human":
                    raise PipelineStateError("This stage is not awaiting its required approval.")
                stage["approvalStatus"] = decision
                stage["approvalEvidence"] = response
                stage["approvalRecordedAt"] = _now()
                if decision == "approved":
                    stage["status"] = "completed"
                    state["status"] = "completed" if self._all_completed(state) else "in_progress"
                    state["activeStageId"] = None
                    state["blockedReason"] = None
                    if state["status"] == "in_progress":
                        self._create_handoffs(state, stage)
                else:
                    stage["status"] = "blocked"
                    stage["blockedReason"] = response
                    state["status"] = "blocked"
                    state["blockedReason"] = response
                    state["activeStageId"] = stage["id"]
            else:
                if decision is not None:
                    raise PipelineStateError("A non-approval response cannot include an approval decision.")
                stage["status"] = "in_progress"
                state["status"] = "in_progress"
                state["activeStageId"] = stage["id"]
            state["humanResponses"].append(
                {
                    "actionId": action_id,
                    "stageId": stage["id"],
                    "actionType": request["type"],
                    "response": response,
                    "decision": decision,
                    "responder": responder,
                    "recordedAt": _now(),
                }
            )
            state["pendingHumanAction"] = None
            _append_event(
                state,
                "human_response_recorded",
                stage["id"],
                f"Recorded {request['type']} response ({decision or 'response'}).",
            )

        return self._update(state_path, mutate)

    def record_review_round(self, state_path: str | Path, stage_id: str) -> dict[str, Any]:
        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] != "in_progress" or state["activeStageId"] != stage_id:
                raise PipelineStateError("Review rounds can only be recorded on the active stage.")
            limit = stage.get("maxReviewRounds", MAX_REVIEW_ROUNDS)
            if not stage["participants"] and "maxReviewRounds" not in stage:
                raise PipelineStateError(f"Stage '{stage_id}' has no review participants.")
            if stage["reviewRound"] >= limit:
                raise PipelineStateError(
                    f"Stage '{stage_id}' already used {limit} review rounds; "
                    "escalate to a human with request-human instead of revising again."
                )
            stage["reviewRound"] += 1
            _append_event(
                state,
                "review_round_recorded",
                stage_id,
                f"Review revision round {stage['reviewRound']} of {limit}.",
            )

        return self._update(state_path, mutate)

    def block_stage(
        self, state_path: str | Path, stage_id: str, reason: str
    ) -> dict[str, Any]:
        reason = _required_text(reason, "Block reason")

        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] not in {"pending", "in_progress"}:
                raise PipelineStateError("Only a pending or active stage can be blocked.")
            if stage["status"] == "in_progress":
                if state["activeStageId"] != stage_id:
                    raise PipelineStateError("Only the active in-progress stage can be blocked.")
                attempt = self._current_attempt(stage)
                attempt["status"] = "blocked"
                attempt["finishedAt"] = _now()
            elif state["activeStageId"] is not None:
                raise PipelineStateError("Another stage is active.")
            stage["status"] = "blocked"
            stage["blockedReason"] = reason
            state["status"] = "blocked"
            state["activeStageId"] = stage_id
            state["blockedReason"] = reason
            _append_event(state, "stage_blocked", stage_id, reason)

        return self._update(state_path, mutate)

    def fail_stage(
        self,
        state_path: str | Path,
        stage_id: str,
        error_code: str,
        message: str,
        retryable: bool,
    ) -> dict[str, Any]:
        error_code = _required_text(error_code, "Error code", 128)
        message = _required_text(message, "Error summary")
        if not isinstance(retryable, bool):
            raise PipelineStateError("retryable must be a boolean.")

        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] != "in_progress" or state["activeStageId"] != stage_id:
                raise PipelineStateError("Only the active in-progress stage can fail.")
            error = {
                "code": error_code,
                "message": message,
                "retryable": retryable,
                "recordedAt": _now(),
            }
            attempt = self._current_attempt(stage)
            attempt["status"] = "failed"
            attempt["finishedAt"] = error["recordedAt"]
            attempt["error"] = error
            stage["status"] = "failed"
            stage["error"] = error
            state["status"] = "failed"
            state["lastError"] = error
            _append_event(state, "stage_failed", stage_id, f"{error_code}: {message}")

        return self._update(state_path, mutate)

    def retry_stage(
        self, state_path: str | Path, stage_id: str, resolution: str
    ) -> dict[str, Any]:
        resolution = _required_text(resolution, "Retry/resolution explanation")

        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] == "failed":
                if not isinstance(stage.get("error"), dict) or not stage["error"].get("retryable"):
                    raise PipelineStateError(f"Stage '{stage_id}' is not marked retryable.")
            elif stage["status"] != "blocked":
                raise PipelineStateError("Only a failed or blocked stage can be retried.")
            stage["status"] = "pending"
            stage["approvalStatus"] = "pending" if stage["approvalRequired"] else "not_required"
            stage["approvalEvidence"] = None
            stage["approvalRecordedAt"] = None
            stage["blockedReason"] = None
            stage["error"] = None
            state["status"] = "in_progress"
            state["activeStageId"] = None
            state["blockedReason"] = None
            state["lastError"] = None
            _append_event(state, "stage_retry_scheduled", stage_id, resolution)

        return self._update(state_path, mutate)

    def reopen_stage(
        self, state_path: str | Path, stage_id: str, reason: str
    ) -> dict[str, Any]:
        """Send a completed stage, and every stage downstream of it, back to pending for rework."""
        reason = _required_text(reason, "Reopen reason")

        def mutate(state: dict[str, Any]) -> None:
            stage = self._stage(state, stage_id)
            if stage["status"] != "completed":
                raise PipelineStateError("Only a completed stage can be reopened.")
            if state.get("pendingHumanAction") is not None:
                raise PipelineStateError("Resolve the pending human action before reopening a stage.")
            if state.get("activeStageId") is not None or state["status"] not in {
                "pending",
                "in_progress",
                "completed",
            }:
                raise PipelineStateError(
                    "A stage is active, blocked, failed or waiting; resolve it (retry-stage) before reopening another."
                )
            affected = {stage_id}
            changed = True
            while changed:
                changed = False
                for candidate in state["stages"]:
                    if candidate["id"] not in affected and affected & set(candidate["dependsOn"]):
                        affected.add(candidate["id"])
                        changed = True
            for target in state["stages"]:
                if target["id"] not in affected:
                    continue
                target["status"] = "pending"
                target["approvalStatus"] = "pending" if target["approvalRequired"] else "not_required"
                target["approvalEvidence"] = None
                target["approvalRecordedAt"] = None
                target["summary"] = None
                target["inputArtifacts"] = []
                target["outputArtifacts"] = []
                target["reviewRound"] = 0
                target["blockedReason"] = None
                target["error"] = None
            state["handoffs"] = [
                handoff for handoff in state["handoffs"] if handoff["fromStageId"] not in affected
            ]
            state["status"] = "in_progress"
            state["activeStageId"] = None
            state["blockedReason"] = None
            state["lastError"] = None
            ordered = [item["id"] for item in state["stages"] if item["id"] in affected]
            _append_event(
                state,
                "stage_reopened",
                stage_id,
                f"Reopened for rework ({', '.join(ordered)} reset to pending): {reason}",
            )

        return self._update(state_path, mutate)

    def relocate(self, previous_workspace: str | Path, workspace: str | Path) -> Path:
        """Record a workspace move that was already done on disk (for example with git mv)."""
        old_path, old_relative = _pipeline_workspace(previous_workspace, self.repository_root)
        new_path, new_relative = _pipeline_workspace(workspace, self.repository_root)
        old_state, new_state = old_path / STATE_FILENAME, new_path / STATE_FILENAME
        if old_state.exists():
            raise PipelineStateError(f"{old_relative} still has a state file; move the directory first.")
        if not new_state.is_file():
            raise PipelineStateError(f"No state file found in the new workspace {new_relative}.")
        lock_path = new_state.with_name(f".{STATE_FILENAME}.lock")
        with _exclusive_lock(lock_path):
            try:
                state = json.loads(new_state.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                raise PipelineStateError(f"Cannot read pipeline state at {new_state}: {error}") from error
            validate_state(state)
            if state["workspacePath"] != old_relative:
                raise PipelineStateError(
                    f"State records workspace '{state['workspacePath']}', not '{old_relative}'."
                )
            if new_path.name != state["featureId"]:
                raise PipelineStateError(f"The workspace must be pipeline/{state['featureId']}.")
            prefix = old_relative + "/"

            def rewrite(paths: list[str]) -> list[str]:
                moved = [new_relative + "/" + item[len(prefix):] if item.startswith(prefix) else item for item in paths]
                for item in moved:
                    if not (self.repository_root / Path(item)).is_file():
                        raise PipelineStateError(f"Artifact no longer exists after the move: {item}")
                return moved

            for stage in state["stages"]:
                stage["inputArtifacts"] = rewrite(stage["inputArtifacts"])
                stage["outputArtifacts"] = rewrite(stage["outputArtifacts"])
            for handoff in state["handoffs"]:
                handoff["inputArtifacts"] = rewrite(handoff["inputArtifacts"])
            state["workspacePath"] = new_relative
            state["revision"] += 1
            state["updatedAt"] = _now()
            _append_event(state, "workspace_relocated", None, f"Workspace moved from {old_relative} to {new_relative}.")
            validate_state(state)
            self._atomic_write(new_state, state)
        return new_state

    def _update(
        self,
        state_path: str | Path,
        mutation: Callable[[dict[str, Any]], None],
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        path = Path(state_path)
        lock_path = path.with_name(f".{STATE_FILENAME}.lock")
        with _exclusive_lock(lock_path):
            state = self.load(path)
            if expected_revision is not None and state["revision"] != expected_revision:
                raise ConcurrentUpdateError(
                    f"State revision changed: expected {expected_revision}, found {state['revision']}."
                )
            mutation(state)
            state["revision"] += 1
            state["updatedAt"] = _now()
            validate_state(state)
            self._atomic_write(path, state)
        return state

    def _atomic_write(self, path: Path, state: dict[str, Any]) -> None:
        temporary_path: Path | None = None
        try:
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{STATE_FILENAME}.", suffix=".tmp", dir=path.parent
            )
            temporary_path = Path(temporary_name)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, path)
        except OSError as error:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise PipelineStateError(f"Could not atomically persist pipeline state at {path}: {error}") from error

    def _artifacts(
        self, artifacts: list[str], require_exists: bool = False
    ) -> list[str]:
        if not isinstance(artifacts, list) or any(not isinstance(item, str) for item in artifacts):
            raise PipelineStateError("Artifact references must be an array of repository-relative paths.")
        normalized: list[str] = []
        for artifact in artifacts:
            relative = _repo_relative_path(artifact, self.repository_root, "Artifact path")
            if require_exists and not (self.repository_root / Path(relative)).is_file():
                raise PipelineStateError(f"Output artifact does not exist: {relative}")
            if relative not in normalized:
                normalized.append(relative)
        return normalized

    @staticmethod
    def _stage(state: dict[str, Any], stage_id: str) -> dict[str, Any]:
        for stage in state["stages"]:
            if stage["id"] == stage_id:
                return stage
        raise PipelineStateError(f"Unknown stage '{stage_id}'.")

    @staticmethod
    def _ensure_runnable(state: dict[str, Any], stage: dict[str, Any]) -> None:
        if state["status"] not in {"pending", "in_progress"}:
            raise PipelineStateError(
                f"Pipeline is {state['status']}; resolve its pending human action, blocker, or error first."
            )
        if state.get("activeStageId") is not None:
            raise PipelineStateError(
                f"Stage '{state['activeStageId']}' is active; complete, pause, block, or fail it first."
            )

    @staticmethod
    def _current_attempt(stage: dict[str, Any]) -> dict[str, Any]:
        if not stage["attempts"] or stage["attempts"][-1]["status"] != "in_progress":
            raise PipelineStateError(f"Stage '{stage['id']}' has no active attempt.")
        return stage["attempts"][-1]

    @staticmethod
    def _all_completed(state: dict[str, Any]) -> bool:
        return all(stage["status"] == "completed" for stage in state["stages"])

    @staticmethod
    def _human_request(
        action_type: str, stage_id: str, question: str, context: str
    ) -> dict[str, Any]:
        return {
            "actionId": str(uuid.uuid4()),
            "type": action_type,
            "stageId": stage_id,
            "question": question,
            "context": context,
            "requestedAt": _now(),
        }

    @staticmethod
    def _create_handoffs(state: dict[str, Any], completed_stage: dict[str, Any]) -> None:
        for target in state["stages"]:
            if completed_stage["id"] not in target["dependsOn"]:
                continue
            key = (completed_stage["id"], target["id"])
            existing = {
                (handoff["fromStageId"], handoff["toStageId"])
                for handoff in state["handoffs"]
            }
            if key in existing:
                continue
            state["handoffs"].append(
                {
                    "fromStageId": completed_stage["id"],
                    "toStageId": target["id"],
                    "owner": target["owner"],
                    "status": "ready",
                    "inputArtifacts": completed_stage["outputArtifacts"],
                    "summary": completed_stage["summary"],
                    "createdAt": _now(),
                }
            )


def _default_workspace(feature_id: str) -> Path:
    if not FEATURE_ID_PATTERN.fullmatch(feature_id):
        raise PipelineStateError("featureId must use letters, digits, dot, underscore, or hyphen.")
    return Path("pipeline") / feature_id


def _print_state(state: dict[str, Any], state_path: Path) -> None:
    summary = {
        "featureId": state["featureId"],
        "runId": state["runId"],
        "status": state["status"],
        "activeStageId": state["activeStageId"],
        "pendingHumanAction": state["pendingHumanAction"],
        "blockedReason": state["blockedReason"],
        "lastError": state["lastError"],
        "revision": state["revision"],
        "statePath": str(state_path),
        "stages": [
            {
                "id": stage["id"],
                "owner": stage["owner"],
                "status": stage["status"],
                "approvalStatus": stage["approvalStatus"],
            }
            for stage in state["stages"]
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="Create a feature's durable pipeline checkpoint.")
    init.add_argument("--feature-id", required=True)
    init.add_argument("--spec-path", required=True)
    init.add_argument("--workspace")
    init.add_argument("--stage-registry", type=Path, default=DEFAULT_STAGE_REGISTRY)

    status = commands.add_parser("status", help="Inspect a feature's current pipeline run.")
    status.add_argument("--feature-id", required=True)
    status.add_argument("--workspace")
    status.add_argument("--run-id")

    start = commands.add_parser("start-stage", help="Start a ready stage.")
    start.add_argument("--feature-id", required=True)
    start.add_argument("--workspace")
    start.add_argument("--stage-id", required=True)
    start.add_argument("--input-artifact", action="append", default=[])

    complete = commands.add_parser("complete-stage", help="Record stage outputs and request approval if required.")
    complete.add_argument("--feature-id", required=True)
    complete.add_argument("--workspace")
    complete.add_argument("--stage-id", required=True)
    complete.add_argument("--summary", required=True)
    complete.add_argument("--output-artifact", action="append", default=[])

    request = commands.add_parser("request-human", help="Pause a stage for explicit human input or decision.")
    request.add_argument("--feature-id", required=True)
    request.add_argument("--workspace")
    request.add_argument("--stage-id", required=True)
    request.add_argument("--type", choices=("input", "decision"), required=True)
    request.add_argument("--question", required=True)
    request.add_argument("--context", default="")

    respond = commands.add_parser("respond-human", help="Record a human response and resume or block the run.")
    respond.add_argument("--feature-id", required=True)
    respond.add_argument("--workspace")
    respond.add_argument("--action-id", required=True)
    respond.add_argument("--response", required=True)
    respond.add_argument("--responder", default="human")
    respond.add_argument("--decision", choices=("approved", "rejected"))

    review = commands.add_parser(
        "bump-review-round",
        help=f"Record one design-review revision round (max {MAX_REVIEW_ROUNDS}) on the active stage.",
    )
    review.add_argument("--feature-id", required=True)
    review.add_argument("--workspace")
    review.add_argument("--stage-id", required=True)

    block = commands.add_parser("block-stage", help="Persist a blocking prerequisite or dependency.")
    block.add_argument("--feature-id", required=True)
    block.add_argument("--workspace")
    block.add_argument("--stage-id", required=True)
    block.add_argument("--reason", required=True)

    fail = commands.add_parser("fail-stage", help="Persist a concise stage failure.")
    fail.add_argument("--feature-id", required=True)
    fail.add_argument("--workspace")
    fail.add_argument("--stage-id", required=True)
    fail.add_argument("--error-code", required=True)
    fail.add_argument("--message", required=True)
    fail.add_argument("--retryable", action="store_true")

    retry = commands.add_parser("retry-stage", help="Explicitly schedule a retry after failure or blocker resolution.")
    retry.add_argument("--feature-id", required=True)
    retry.add_argument("--workspace")
    retry.add_argument("--stage-id", required=True)
    retry.add_argument("--resolution", required=True)

    reopen = commands.add_parser(
        "reopen-stage",
        help="Send a completed stage and everything downstream back to pending for rework.",
    )
    reopen.add_argument("--feature-id", required=True)
    reopen.add_argument("--workspace")
    reopen.add_argument("--stage-id", required=True)
    reopen.add_argument("--reason", required=True)

    relocate = commands.add_parser(
        "relocate",
        help="Record a feature workspace move already made on disk (git mv); rewrites the state's paths.",
    )
    relocate.add_argument("--previous-workspace", required=True)
    relocate.add_argument("--workspace", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    store = PipelineStateStore()
    try:
        if args.command == "init":
            workspace = args.workspace or _default_workspace(args.feature_id)
            path = store.initialize(
                args.feature_id,
                args.spec_path,
                workspace,
                load_stage_registry(args.stage_registry),
            )
            print(f"Initialized feature {args.feature_id} at {path}")
            return 0

        if args.command == "relocate":
            path = store.relocate(args.previous_workspace, args.workspace)
            print(f"Relocated pipeline state to {path}")
            return 0

        path, state = store.find(
            args.feature_id,
            getattr(args, "workspace", None),
            getattr(args, "run_id", None),
        )
        if args.command == "status":
            _print_state(state, path)
            return 0

        if args.command == "start-stage":
            state = store.start_stage(path, args.stage_id, args.input_artifact)
        elif args.command == "complete-stage":
            state = store.complete_stage(
                path, args.stage_id, args.summary, args.output_artifact
            )
        elif args.command == "request-human":
            state = store.request_human(
                path, args.stage_id, args.type, args.question, args.context
            )
        elif args.command == "respond-human":
            pending = state.get("pendingHumanAction")
            if pending is None or pending.get("actionId") != args.action_id:
                raise PipelineStateError("No matching pending human action exists.")
            state = store.respond_human(
                path,
                args.action_id,
                args.response,
                args.responder,
                args.decision,
            )
        elif args.command == "bump-review-round":
            state = store.record_review_round(path, args.stage_id)
        elif args.command == "block-stage":
            state = store.block_stage(path, args.stage_id, args.reason)
        elif args.command == "fail-stage":
            state = store.fail_stage(
                path, args.stage_id, args.error_code, args.message, args.retryable
            )
        elif args.command == "retry-stage":
            state = store.retry_stage(path, args.stage_id, args.resolution)
        elif args.command == "reopen-stage":
            state = store.reopen_stage(path, args.stage_id, args.reason)
        _print_state(state, path)
        return 0
    except PipelineStateError as error:
        print(f"Pipeline state error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

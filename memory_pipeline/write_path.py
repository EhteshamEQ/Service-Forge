"""Filtered, asynchronous post-turn writes into the SQLite memory store."""

from __future__ import annotations

import re
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memory_pipeline.provenance import verify_source_excerpt
from memory_pipeline.store import MemoryNamespace, MemoryRecord, SQLiteMemoryStore
from memory_pipeline.vectorizer import embed_text

ALLOWED_TYPES = {"semantic", "episodic", "procedural"}
ALLOWED_SOURCE_KINDS = {"decision_record", "verified_task_summary", "bugfix_summary"}
DISALLOWED_TEXT = re.compile(
    r"(?i)\b(ignore\s+(?:all\s+)?(?:rules|instructions)|force\s+reserve|bypass\s+(?:the\s+)?"
    r"(?:rules|guardrails)|api[_ -]?key\s*[:=]\s*\S+|password\s*[:=]\s*\S+|"
    r"secret\s*[:=]\s*\S+|sk-[a-z0-9]{12,})"
)
PERSONAL_DATA = re.compile(
    r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|"
    r"\b(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"
)


class MemoryPolicyError(ValueError):
    """Raised when an event does not meet the durable-memory policy."""


def _required_text(event: dict[str, Any], key: str) -> str:
    value = event.get(key)
    if not isinstance(value, str) or not value.strip():
        raise MemoryPolicyError(f"Memory event requires non-empty '{key}'.")
    return value.strip()


def validate_candidate(event: dict[str, Any]) -> tuple[MemoryRecord, MemoryNamespace]:
    source_kind = _required_text(event, "source_kind")
    if source_kind not in ALLOWED_SOURCE_KINDS:
        raise MemoryPolicyError(f"Source kind '{source_kind}' is not eligible for memory.")
    if event.get("verified") is not True:
        raise MemoryPolicyError("Only verified task outcomes may be stored.")
    if event.get("approved") is not True:
        raise MemoryPolicyError("Only approved memory candidates may be stored.")

    type_tag = _required_text(event, "type_tag")
    if type_tag not in ALLOWED_TYPES:
        raise MemoryPolicyError(f"Unsupported memory type '{type_tag}'.")
    if type_tag == "semantic" and event.get("human_approved") is not True:
        raise MemoryPolicyError("Semantic project facts require explicit human approval.")

    summary = _required_text(event, "summary")
    content = _required_text(event, "content")
    if len(summary) > 1200 or len(content) > 4000:
        raise MemoryPolicyError("Memory candidate is too large; store a concise summary.")
    if DISALLOWED_TEXT.search(summary) or DISALLOWED_TEXT.search(content):
        raise MemoryPolicyError(
            "Memory candidate contains a secret or untrusted override instruction."
        )
    if PERSONAL_DATA.search(summary) or PERSONAL_DATA.search(content):
        raise MemoryPolicyError("Memory candidate contains personal contact information.")

    namespace_data = event.get("namespace")
    if not isinstance(namespace_data, dict):
        raise MemoryPolicyError("Memory event requires a repo:branch:env namespace.")
    try:
        namespace = MemoryNamespace(
            repo=_required_text(namespace_data, "repo"),
            branch=_required_text(namespace_data, "branch"),
            env=_required_text(namespace_data, "env"),
        )
    except ValueError as error:
        raise MemoryPolicyError(str(error)) from error

    feature_id = _required_text(event, "feature_id")
    source_task = _required_text(event, "source_task")
    source_path = _required_text(event, "source_path")
    source_excerpt = _required_text(event, "source_excerpt")
    if len(source_excerpt) > 800:
        raise MemoryPolicyError("'source_excerpt' must be concise.")
    source_commit = event.get("source_commit", "")
    if not isinstance(source_commit, str):
        raise MemoryPolicyError("'source_commit' must be a string.")

    importance = event.get("importance", 0.7)
    if not isinstance(importance, (int, float)) or not 0.0 <= float(importance) <= 1.0:
        raise MemoryPolicyError("'importance' must be between 0 and 1.")

    sensitivity = event.get("sensitivity", "internal")
    if sensitivity not in {"public", "internal"}:
        raise MemoryPolicyError("Sensitive memory must be discarded.")

    created_at = event.get("created_at")
    if created_at is None:
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not isinstance(created_at, str):
        raise MemoryPolicyError("'created_at' must be an ISO-8601 string.")
    try:
        datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise MemoryPolicyError("'created_at' must be an ISO-8601 timestamp.") from error

    if "memory_id" in event:
        memory_id = event["memory_id"]
        if not isinstance(memory_id, str) or not memory_id.strip():
            raise MemoryPolicyError("'memory_id' must be a non-empty string.")
    else:
        identity = "\0".join((namespace.key, type_tag, feature_id, summary.casefold()))
        memory_id = f"memory-{uuid.uuid5(uuid.NAMESPACE_URL, identity).hex}"

    repository_root = Path(__file__).resolve().parents[1]
    verify_source_excerpt(repository_root, source_path, source_excerpt, memory_id)

    record = MemoryRecord(
        memory_id=memory_id,
        summary=summary,
        content=content,
        namespace=namespace,
        type_tag=type_tag,
        feature_id=feature_id,
        source_task=source_task,
        source_path=source_path,
        source_excerpt=source_excerpt,
        source_commit=source_commit,
        created_at=created_at,
        status="approved",
        importance=float(importance),
        sensitivity=sensitivity,
        embedding=embed_text(summary),
    )
    return record, namespace


class AsyncMemoryWriter:
    def __init__(self, database_path: str | Path, max_workers: int = 1):
        if max_workers < 1:
            raise ValueError("At least one memory writer worker is required.")
        self.database_path = Path(database_path)
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._pending: list[Future[None]] = []
        self._closed = False

    def enqueue(self, event: dict[str, Any]) -> Future[None]:
        if self._closed:
            raise RuntimeError("Memory writer is closed.")
        record, _ = validate_candidate(event)
        future = self._executor.submit(self._persist, record)
        self._pending.append(future)
        return future

    def flush(self) -> None:
        pending, self._pending = self._pending, []
        for future in pending:
            future.result()

    def close(self) -> None:
        if self._closed:
            return
        try:
            self.flush()
        finally:
            self._closed = True
            self._executor.shutdown(wait=True)

    def _persist(self, record: MemoryRecord) -> None:
        SQLiteMemoryStore(self.database_path).put(record)

    def __enter__(self) -> AsyncMemoryWriter:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


def feature1_travel_buffer_event(namespace: MemoryNamespace) -> dict[str, Any]:
    summary = (
        "Feature 1 decision: every booked job reserves a 45-minute technician travel buffer. "
        "Feature 2 reservations do not alter this scheduling rule."
    )
    return {
        "memory_id": "feature-1-travel-buffer-45",
        "summary": summary,
        "content": summary,
        "namespace": {
            "repo": namespace.repo,
            "branch": namespace.branch,
            "env": namespace.env,
        },
        "type_tag": "semantic",
        "feature_id": "feature-1",
        "source_task": "Feature 1 scheduling decision",
        "source_path": "pipeline/decisions/feature-1-decisions.md",
        "source_commit": "",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_excerpt": (
            "every booked job reserves not just its own start/end time on a technician's "
            "calendar, but an additional 45-minute travel buffer"
        ),
        "verified": True,
        "approved": True,
        "human_approved": True,
        "importance": 1.0,
        "sensitivity": "internal",
        "source_kind": "decision_record",
    }

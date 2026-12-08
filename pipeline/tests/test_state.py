from __future__ import annotations

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from pipeline import state


class PipelineStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        (self.root / "pipeline").mkdir()
        self.store = state.PipelineStateStore(self.root)
        self.spec_path = self.root / "pipeline" / "features" / "feature-alpha.md"
        self.spec_path.parent.mkdir(parents=True)
        self.spec_path.write_text("# Feature Alpha\nApproved requirements.\n", encoding="utf-8")
        self.stages = [
            {
                "id": "requirements",
                "owner": "ba-agent",
                "participants": [],
                "dependsOn": [],
                "approvalRequired": True,
            },
            {
                "id": "design",
                "owner": "architect-agent",
                "participants": ["design-review-agent"],
                "dependsOn": ["requirements"],
                "approvalRequired": True,
            },
            {
                "id": "implementation",
                "owner": "developer-agent",
                "participants": [],
                "dependsOn": ["design"],
                "approvalRequired": False,
            },
            {
                "id": "verification",
                "owner": "tester-agent",
                "participants": [],
                "dependsOn": ["implementation"],
                "approvalRequired": True,
            },
        ]
        self.workspace = Path("pipeline") / "features" / "feature-alpha"
        self.state_path = self.store.initialize(
            "feature-alpha", self.spec_path, self.workspace, self.stages
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _artifact(self, name: str, content: str = "verified output") -> str:
        path = self.root / "pipeline" / "features" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path.relative_to(self.root).as_posix()

    def test_initial_state_persists_and_can_be_found_by_feature(self) -> None:
        reloaded = self.store.load(self.state_path)
        path, found = self.store.find("feature-alpha")

        self.assertEqual(self.state_path, path)
        self.assertEqual(reloaded, found)
        self.assertEqual("pending", found["status"])
        self.assertEqual(0, found["revision"])
        self.assertEqual("not_required", found["stages"][2]["approvalStatus"])
        statuses = json.loads(
            Path(state.__file__).with_name("state.schema.json").read_text(encoding="utf-8")
        )["$defs"]["status"]["enum"]
        self.assertIn("waiting_for_human", statuses)
        self.assertEqual(6, len(statuses))

    def test_review_rounds_are_capped_at_three_then_require_escalation(self) -> None:
        self.store.start_stage(self.state_path, "requirements")
        with self.assertRaises(state.PipelineStateError):
            self.store.record_review_round(self.state_path, "requirements")

        requirements = self._artifact("feature-alpha-requirements.md")
        self.store.complete_stage(self.state_path, "requirements", "Ready.", [requirements])
        action = self.store.load(self.state_path)["pendingHumanAction"]["actionId"]
        self.store.respond_human(self.state_path, action, "Approved.", decision="approved")
        self.store.start_stage(self.state_path, "design")

        for expected in (1, 2, 3):
            result = self.store.record_review_round(self.state_path, "design")
            self.assertEqual(expected, result["stages"][1]["reviewRound"])
        with self.assertRaisesRegex(state.PipelineStateError, "escalate to a human"):
            self.store.record_review_round(self.state_path, "design")
        self.assertEqual(3, self.store.load(self.state_path)["stages"][1]["reviewRound"])

    def test_state_validation_rejects_malformed_nested_records(self) -> None:
        original = self.store.load(self.state_path)
        invalid_states = []

        invalid_attempt = json.loads(json.dumps(original))
        invalid_attempt["stages"][0]["attempts"] = [
            {
                "number": 1,
                "status": "in_progress",
                "startedAt": "not-a-date",
                "finishedAt": None,
                "error": None,
            }
        ]
        invalid_attempt["stages"][0]["status"] = "in_progress"
        invalid_attempt["status"] = "in_progress"
        invalid_attempt["activeStageId"] = "requirements"
        invalid_states.append(invalid_attempt)

        invalid_event = json.loads(json.dumps(original))
        invalid_event["events"][0]["createdAt"] = "not-a-date"
        invalid_states.append(invalid_event)

        invalid_registry_reference = json.loads(json.dumps(original))
        invalid_registry_reference["handoffs"] = [
            {
                "fromStageId": "missing-stage",
                "toStageId": "design",
                "owner": "architect-agent",
                "status": "ready",
                "inputArtifacts": [],
                "summary": "Invalid handoff",
                "createdAt": original["createdAt"],
            }
        ]
        invalid_states.append(invalid_registry_reference)

        missing_required_field = json.loads(json.dumps(original))
        del missing_required_field["activeStageId"]
        invalid_states.append(missing_required_field)

        for invalid_state in invalid_states:
            with self.subTest(state=invalid_state):
                with self.assertRaises(state.PipelineStateError):
                    state.validate_state(invalid_state)

    def test_dependencies_and_human_approval_gate_are_enforced(self) -> None:
        with self.assertRaisesRegex(state.PipelineStateError, "prerequisites"):
            self.store.start_stage(self.state_path, "design")

        self.store.start_stage(self.state_path, "requirements")
        requirements_artifact = self._artifact("feature-alpha/requirements.md")
        waiting = self.store.complete_stage(
            self.state_path,
            "requirements",
            "Requirements are complete and ready for review.",
            [requirements_artifact],
        )
        self.assertEqual("waiting_for_human", waiting["status"])
        self.assertEqual("approval", waiting["pendingHumanAction"]["type"])
        action_id = waiting["pendingHumanAction"]["actionId"]
        before_rejected_response = self.state_path.read_text(encoding="utf-8")

        with self.assertRaisesRegex(state.PipelineStateError, "explicitly approve or reject"):
            self.store.respond_human(
                self.state_path, action_id, "Looks good, but no explicit decision."
            )
        self.assertEqual(before_rejected_response, self.state_path.read_text(encoding="utf-8"))

        approved = self.store.respond_human(
            self.state_path,
            action_id,
            "Approved by the human reviewer.",
            responder="reviewer",
            decision="approved",
        )
        self.assertEqual("in_progress", approved["status"])
        self.assertEqual("completed", approved["stages"][0]["status"])
        self.assertEqual("approved", approved["stages"][0]["approvalStatus"])
        self.assertEqual(
            ["pipeline/features/feature-alpha/requirements.md"],
            approved["handoffs"][0]["inputArtifacts"],
        )

        design = self.store.start_stage(self.state_path, "design")
        self.assertEqual([requirements_artifact], design["stages"][1]["inputArtifacts"])

    def test_human_input_pauses_then_resumes_after_recording_response(self) -> None:
        single_stage_store = state.PipelineStateStore(self.root)
        path = single_stage_store.initialize(
            "feature-input",
            self.spec_path,
            Path("pipeline") / "features" / "feature-input",
            [
                {
                    "id": "analysis",
                    "owner": "ba-agent",
                    "dependsOn": [],
                    "approvalRequired": False,
                }
            ],
        )
        single_stage_store.start_stage(path, "analysis")
        waiting = single_stage_store.request_human(
            path,
            "analysis",
            "input",
            "Which deployment environment should this feature target?",
            "The specification does not identify an environment.",
        )
        self.assertEqual("waiting_for_human", waiting["status"])

        resumed = single_stage_store.respond_human(
            path,
            waiting["pendingHumanAction"]["actionId"],
            "Use the test environment.",
            responder="user",
        )
        self.assertEqual("in_progress", resumed["status"])
        self.assertEqual("in_progress", resumed["stages"][0]["status"])
        self.assertEqual("Use the test environment.", resumed["humanResponses"][0]["response"])
        self.assertIsNone(resumed["pendingHumanAction"])

    def test_stage_error_is_persisted_and_only_explicit_retry_starts_another_attempt(self) -> None:
        self.store.start_stage(self.state_path, "requirements")
        failed = self.store.fail_stage(
            self.state_path,
            "requirements",
            "SPECIALIST_TIMEOUT",
            "The requirements agent did not return a result.",
            retryable=True,
        )
        self.assertEqual("failed", failed["status"])
        self.assertTrue(failed["stages"][0]["attempts"][0]["error"]["retryable"])
        with self.assertRaisesRegex(state.PipelineStateError, "resolve its pending"):
            self.store.start_stage(self.state_path, "design")

        with self.assertRaisesRegex(state.PipelineStateError, "failed or blocked"):
            self.store.retry_stage(self.state_path, "design", "No failure exists.")
        retried = self.store.retry_stage(
            self.state_path, "requirements", "Retry after confirming the specialist is available."
        )
        self.assertEqual("in_progress", retried["status"])
        restarted = self.store.start_stage(self.state_path, "requirements")
        self.assertEqual(2, len(restarted["stages"][0]["attempts"]))
        self.assertEqual("failed", restarted["stages"][0]["attempts"][0]["status"])
        self.assertEqual("in_progress", restarted["stages"][0]["attempts"][1]["status"])

    def test_blocker_requires_explicit_resolution_before_retry(self) -> None:
        self.store.start_stage(self.state_path, "requirements")
        blocked = self.store.block_stage(
            self.state_path, "requirements", "Required product owner is unavailable."
        )
        self.assertEqual("blocked", blocked["status"])
        self.assertEqual(
            "Required product owner is unavailable.",
            blocked["stages"][0]["blockedReason"],
        )
        resumed = self.store.retry_stage(
            self.state_path, "requirements", "Product owner supplied the missing requirements."
        )
        self.assertEqual("pending", resumed["stages"][0]["status"])
        self.assertEqual("in_progress", resumed["status"])

    def test_pending_stage_can_record_a_missing_prerequisite_without_starting(self) -> None:
        blocked = self.store.block_stage(
            self.state_path, "design", "The requirements stage has not been approved."
        )
        self.assertEqual("blocked", blocked["status"])
        self.assertEqual("blocked", blocked["stages"][1]["status"])
        self.assertEqual([], blocked["stages"][1]["attempts"])
        self.assertEqual("pending", blocked["stages"][0]["status"])

    def test_approval_rejection_blocks_and_never_completes_the_stage(self) -> None:
        self.store.start_stage(self.state_path, "requirements")
        waiting = self.store.complete_stage(
            self.state_path, "requirements", "Spec draft ready for human review."
        )
        rejected = self.store.respond_human(
            self.state_path,
            waiting["pendingHumanAction"]["actionId"],
            "Please clarify the acceptance criteria.",
            decision="rejected",
        )
        self.assertEqual("blocked", rejected["status"])
        self.assertEqual("blocked", rejected["stages"][0]["status"])
        self.assertEqual("rejected", rejected["stages"][0]["approvalStatus"])
        self.assertEqual("pending", rejected["stages"][1]["status"])

    def test_non_retryable_failure_cannot_be_retried(self) -> None:
        self.store.start_stage(self.state_path, "requirements")
        self.store.fail_stage(
            self.state_path,
            "requirements",
            "INVALID_OUTPUT",
            "The output did not satisfy the required format.",
            retryable=False,
        )
        with self.assertRaisesRegex(state.PipelineStateError, "not marked retryable"):
            self.store.retry_stage(self.state_path, "requirements", "No recovery evidence.")

    def test_output_artifact_must_exist_before_stage_can_complete(self) -> None:
        self.store.start_stage(self.state_path, "requirements")
        before = self.state_path.read_text(encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "does not exist"):
            self.store.complete_stage(
                self.state_path,
                "requirements",
                "Missing artifact.",
                ["pipeline/features/feature-alpha/not-created.md"],
            )
        self.assertEqual(before, self.state_path.read_text(encoding="utf-8"))

    def test_bad_json_and_unknown_schema_fail_closed_without_overwrite(self) -> None:
        original = self.state_path.read_text(encoding="utf-8")
        self.state_path.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "malformed JSON"):
            self.store.load(self.state_path)
        self.assertEqual("{", self.state_path.read_text(encoding="utf-8"))

        state_document = json.loads(original)
        state_document["schemaVersion"] = 999
        self.state_path.write_text(json.dumps(state_document), encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "Unsupported pipeline state"):
            self.store.load(self.state_path)
        self.assertEqual(999, json.loads(self.state_path.read_text(encoding="utf-8"))["schemaVersion"])

    def test_failed_atomic_replace_keeps_previous_state_intact(self) -> None:
        original = self.store.load(self.state_path)
        with patch("pipeline.state.os.replace", side_effect=OSError("simulated replace failure")):
            with self.assertRaisesRegex(state.PipelineStateError, "atomically persist"):
                self.store.start_stage(self.state_path, "requirements")
        self.assertEqual(original, self.store.load(self.state_path))
        self.assertEqual(
            [],
            list(self.state_path.parent.glob(f".{state.STATE_FILENAME}.*.tmp")),
        )

    def test_concurrent_start_requests_do_not_create_duplicate_attempts(self) -> None:
        def start() -> str:
            try:
                self.store.start_stage(self.state_path, "requirements")
                return "started"
            except state.PipelineStateError:
                return "rejected"

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: start(), range(2)))
        self.assertCountEqual(["started", "rejected"], results)
        stored = self.store.load(self.state_path)
        self.assertEqual(1, len(stored["stages"][0]["attempts"]))
        self.assertEqual(1, stored["revision"])

    def test_feature_lookup_requires_run_id_when_multiple_workspaces_match(self) -> None:
        other_workspace = Path("pipeline") / "archive" / "feature-alpha"
        other_path = self.store.initialize(
            "feature-alpha", self.spec_path, other_workspace, self.stages
        )
        with self.assertRaisesRegex(state.PipelineStateError, "multiple runs"):
            self.store.find("feature-alpha")
        run_id = self.store.load(other_path)["runId"]
        found_path, found = self.store.find("feature-alpha", run_id=run_id)
        self.assertEqual(other_path, found_path)
        self.assertEqual(run_id, found["runId"])

    def test_stage_registry_rejects_cycles_and_unknown_dependencies(self) -> None:
        with self.assertRaisesRegex(state.PipelineStateError, "cycle"):
            state._validate_stage_definitions(
                [
                    {"id": "a", "owner": "agent", "dependsOn": ["b"]},
                    {"id": "b", "owner": "agent", "dependsOn": ["a"]},
                ]
            )
        with self.assertRaisesRegex(state.PipelineStateError, "unknown stage"):
            state._validate_stage_definitions(
                [{"id": "a", "owner": "agent", "dependsOn": ["missing"]}]
            )

    def test_workspace_and_artifact_paths_cannot_escape_repository(self) -> None:
        with self.assertRaisesRegex(state.PipelineStateError, "inside the repository pipeline"):
            self.store.initialize(
                "feature-outside",
                self.spec_path,
                self.root.parent / "outside",
                self.stages,
            )
        self.store.start_stage(self.state_path, "requirements")
        with self.assertRaisesRegex(state.PipelineStateError, "inside the repository"):
            self.store.complete_stage(
                self.state_path,
                "requirements",
                "Invalid output path.",
                [str(self.root.parent / "outside.md")],
            )


if __name__ == "__main__":
    unittest.main()

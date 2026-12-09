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
        self.workspace = Path("pipeline") / "feature-alpha"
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

    def test_a_stage_can_set_its_own_lower_round_cap_without_participants(self) -> None:
        stages = [
            {
                "id": "review",
                "owner": "review-agent",
                "participants": [],
                "dependsOn": [],
                "approvalRequired": False,
                "maxReviewRounds": 2,
            }
        ]
        spec = self.spec_path.with_name("feature-beta.md")
        spec.write_text("# Feature Beta\n", encoding="utf-8")
        path = self.store.initialize("feature-beta", spec, Path("pipeline") / "feature-beta", stages)
        self.store.start_stage(path, "review")
        for expected in (1, 2):
            self.assertEqual(expected, self.store.record_review_round(path, "review")["stages"][0]["reviewRound"])
        with self.assertRaisesRegex(state.PipelineStateError, "already used 2 review rounds"):
            self.store.record_review_round(path, "review")
        self.assertEqual(2, self.store.load(path)["stages"][0]["maxReviewRounds"])

    def test_max_review_rounds_must_be_an_integer_from_one_to_three(self) -> None:
        spec = self.spec_path.with_name("feature-gamma.md")
        spec.write_text("# Feature Gamma\n", encoding="utf-8")
        for bad in (0, 4, True, "2", 1.5):
            with self.subTest(value=bad):
                stages = [
                    {
                        "id": "review",
                        "owner": "review-agent",
                        "participants": [],
                        "dependsOn": [],
                        "approvalRequired": False,
                        "maxReviewRounds": bad,
                    }
                ]
                with self.assertRaisesRegex(state.PipelineStateError, "maxReviewRounds"):
                    self.store.initialize(
                        "feature-gamma", spec, Path("pipeline") / "feature-gamma", stages
                    )

    def test_the_shipped_registry_gives_the_review_stage_a_two_round_cap(self) -> None:
        registry = json.loads(
            (Path(state.__file__).with_name("stages.json")).read_text(encoding="utf-8")
        )["stages"]
        review = next(stage for stage in registry if stage["id"] == "review")
        self.assertEqual(2, review["maxReviewRounds"])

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
        input_spec = self.root / "pipeline" / "features" / "feature-input.md"
        input_spec.write_text("# Feature Input\n", encoding="utf-8")
        path = single_stage_store.initialize(
            "feature-input",
            input_spec,
            Path("pipeline") / "feature-input",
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
        other_workspace = self.root / "pipeline" / "feature-alpha-copy"
        other_workspace.mkdir()
        copied = json.loads(self.state_path.read_text(encoding="utf-8"))
        copied["runId"] = "11111111-1111-4111-8111-111111111111"
        copied["workspacePath"] = "pipeline/feature-alpha-copy"
        other_path = other_workspace / state.STATE_FILENAME
        other_path.write_text(json.dumps(copied), encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "multiple runs"):
            self.store.find("feature-alpha")
        run_id = self.store.load(other_path)["runId"]
        found_path, found = self.store.find("feature-alpha", run_id=run_id)
        self.assertEqual(other_path.resolve(), found_path.resolve())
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

    def _run_stage(self, stage_id: str, artifact: str | None = None) -> None:
        self.store.start_stage(self.state_path, stage_id)
        outputs = [artifact] if artifact else []
        done = self.store.complete_stage(self.state_path, stage_id, f"{stage_id} done.", outputs)
        if done["pendingHumanAction"] is not None:
            self.store.respond_human(
                self.state_path,
                done["pendingHumanAction"]["actionId"],
                "Approved by the human reviewer.",
                decision="approved",
            )

    def _run_all_stages(self, workspace_artifact: str | None = None) -> None:
        for stage_id in ("requirements", "design", "implementation", "verification"):
            self._run_stage(stage_id, workspace_artifact if stage_id == "design" else None)

    def test_workspace_must_be_one_level_named_for_the_feature_and_not_reserved(self) -> None:
        for bad, message in (
            (Path("pipeline") / "features" / "feature-beta", "exactly one level"),
            (Path("pipeline") / "archive" / "feature-beta", "exactly one level"),
            (Path("pipeline") / "shared", "reserved"),
            (Path("pipeline") / "rules", "reserved"),
            (Path("pipeline") / "feature-other", "must be pipeline/feature-beta"),
        ):
            with self.subTest(workspace=str(bad)):
                spec = self.root / "pipeline" / "features" / "feature-beta.md"
                spec.write_text("# Beta\n", encoding="utf-8")
                with self.assertRaisesRegex(state.PipelineStateError, message):
                    self.store.initialize("feature-beta", spec, bad, self.stages)
        self.assertFalse((self.root / "pipeline" / "shared").exists())

    def test_spec_must_be_a_feature_spec_named_for_the_feature(self) -> None:
        other = self.root / "pipeline" / "features" / "feature-gamma.md"
        other.write_text("# Gamma\n", encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "must match the feature id"):
            self.store.initialize("feature-beta", other, Path("pipeline") / "feature-beta", self.stages)
        with self.assertRaisesRegex(state.PipelineStateError, "pipeline/features/<feature-id>.md"):
            self.store.initialize(
                "feature-beta",
                self.root / "pipeline" / "notes" / "feature-beta.md",
                Path("pipeline") / "feature-beta",
                self.stages,
            )

    def test_spec_may_be_planned_but_the_first_stage_cannot_complete_without_it(self) -> None:
        planned = self.root / "pipeline" / "features" / "feature-planned.md"
        path = self.store.initialize(
            "feature-planned", planned, Path("pipeline") / "feature-planned", self.stages
        )
        self.store.start_stage(path, "requirements")
        before = path.read_text(encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "specification exists"):
            self.store.complete_stage(path, "requirements", "No spec was written.", [])
        self.assertEqual(before, path.read_text(encoding="utf-8"))
        planned.write_text("# Planned\n", encoding="utf-8")
        waiting = self.store.complete_stage(path, "requirements", "Spec written.", [])
        self.assertEqual("waiting_for_human", waiting["status"])

    def test_reopen_resets_the_stage_and_everything_downstream_and_keeps_history(self) -> None:
        self._run_all_stages(self._artifact("feature-alpha/adr.md"))
        self.assertEqual("completed", self.store.load(self.state_path)["status"])

        reopened = self.store.reopen_stage(self.state_path, "implementation", "QA found a defect.")

        by_id = {stage["id"]: stage for stage in reopened["stages"]}
        self.assertEqual("completed", by_id["requirements"]["status"])
        self.assertEqual("completed", by_id["design"]["status"])
        for stage_id in ("implementation", "verification"):
            self.assertEqual("pending", by_id[stage_id]["status"])
            self.assertEqual([], by_id[stage_id]["outputArtifacts"])
            self.assertEqual(1, len(by_id[stage_id]["attempts"]), "history is kept")
        self.assertEqual("pending", by_id["verification"]["approvalStatus"])
        self.assertEqual("in_progress", reopened["status"])
        self.assertIsNone(reopened["activeStageId"])
        self.assertEqual("stage_reopened", reopened["events"][-1]["type"])
        self.assertNotIn("implementation", [h["fromStageId"] for h in reopened["handoffs"]])
        self.assertIn("design", [h["fromStageId"] for h in reopened["handoffs"]])

        self.store.start_stage(self.state_path, "implementation")
        again = self.store.load(self.state_path)
        self.assertEqual(2, again["stages"][2]["attempts"][-1]["number"])

    def test_reopen_is_refused_for_incomplete_stages_active_stages_and_pending_human_actions(self) -> None:
        with self.assertRaisesRegex(state.PipelineStateError, "Only a completed stage"):
            self.store.reopen_stage(self.state_path, "requirements", "Too early.")
        self._run_stage("requirements")
        self.store.start_stage(self.state_path, "design")
        with self.assertRaisesRegex(state.PipelineStateError, "active"):
            self.store.reopen_stage(self.state_path, "requirements", "Design is running.")
        done = self.store.complete_stage(self.state_path, "design", "Design done.", [])
        self.assertEqual("approval", done["pendingHumanAction"]["type"])
        before = self.state_path.read_text(encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "pending human action"):
            self.store.reopen_stage(self.state_path, "requirements", "Waiting for approval.")
        self.assertEqual(before, self.state_path.read_text(encoding="utf-8"))

    def _legacy_run(self, feature_id: str) -> tuple[Path, str]:
        """A finished first stage in a workspace whose recorded path is the old layout (pipeline/legacy-<id>)."""
        spec = self.root / "pipeline" / "features" / f"{feature_id}.md"
        spec.write_text("# Legacy feature\n", encoding="utf-8")
        path = self.store.initialize(feature_id, spec, Path("pipeline") / feature_id, self.stages)
        artifact = path.parent / "adr.md"
        artifact.write_text("adr", encoding="utf-8")
        self.store.start_stage(path, "requirements")
        done = self.store.complete_stage(path, "requirements", "Spec ready.", [f"pipeline/{feature_id}/adr.md"])
        self.store.respond_human(path, done["pendingHumanAction"]["actionId"], "Approved.", decision="approved")
        legacy = f"pipeline/legacy-{feature_id}"
        path.write_text(path.read_text(encoding="utf-8").replace(f"pipeline/{feature_id}", legacy), encoding="utf-8")
        return path, legacy

    def test_relocate_rewrites_workspace_and_artifact_paths_after_a_move(self) -> None:
        path, legacy = self._legacy_run("feature-delta")
        with self.assertRaisesRegex(state.PipelineStateError, "path does not match"):
            self.store.load(path)

        moved = self.store.relocate(legacy, "pipeline/feature-delta")

        self.assertEqual(path, moved)
        stored = self.store.load(moved)
        self.assertEqual("pipeline/feature-delta", stored["workspacePath"])
        self.assertEqual(["pipeline/feature-delta/adr.md"], stored["stages"][0]["outputArtifacts"])
        self.assertEqual(["pipeline/feature-delta/adr.md"], stored["handoffs"][0]["inputArtifacts"])
        self.assertEqual("workspace_relocated", stored["events"][-1]["type"])
        self.assertEqual(self.store.find("feature-delta")[1]["runId"], stored["runId"])

    def test_relocate_requires_the_workspace_to_be_named_for_the_feature(self) -> None:
        import shutil

        path, legacy = self._legacy_run("feature-zeta")
        shutil.move(str(path.parent), str(self.root / "pipeline" / "wrong-name"))
        before = (self.root / "pipeline" / "wrong-name" / state.STATE_FILENAME).read_text(encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "must be pipeline/feature-zeta"):
            self.store.relocate(legacy, "pipeline/wrong-name")
        self.assertEqual(before, (self.root / "pipeline" / "wrong-name" / state.STATE_FILENAME).read_text(encoding="utf-8"))

    def test_relocate_refuses_when_an_artifact_did_not_move(self) -> None:
        import shutil

        spec = self.root / "pipeline" / "features" / "feature-eps.md"
        spec.write_text("# Eps\n", encoding="utf-8")
        path = self.store.initialize("feature-eps", spec, Path("pipeline") / "feature-eps", self.stages)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["workspacePath"] = "pipeline/old-eps"
        data["stages"][0]["outputArtifacts"] = ["pipeline/old-eps/missing.md"]
        shutil.rmtree(self.root / "pipeline" / "feature-eps")
        (self.root / "pipeline" / "feature-eps").mkdir()
        (self.root / "pipeline" / "feature-eps" / state.STATE_FILENAME).write_text(json.dumps(data), encoding="utf-8")
        before = (self.root / "pipeline" / "feature-eps" / state.STATE_FILENAME).read_text(encoding="utf-8")
        with self.assertRaisesRegex(state.PipelineStateError, "no longer exists"):
            self.store.relocate("pipeline/old-eps", "pipeline/feature-eps")
        self.assertEqual(before, (self.root / "pipeline" / "feature-eps" / state.STATE_FILENAME).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

# Pipeline-level decisions

Decisions about the delivery pipeline itself (stages, state machine, agent protocol, layout). They apply to every feature, so they do not belong in a `feature-N-decisions.md` log.
Earlier pipeline-level entries (hardening after B4, the C1 verification layer) are still in `feature-2-decisions.md`; the long-term memory store cites that file, so it was not rewritten.

## Decision: one workspace per feature, shared material elsewhere (2026-12-09)
- **Layout.** A feature is `feature-<N>-<slug>`. Its spec is `pipeline/features/<feature-id>.md`, its workspace is `pipeline/<feature-id>/` (ADR, review, plan, plan check, test plan, validation results, run state and any feature-specific design documents).
  Feature 2 moved from `pipeline/feature2/` to `pipeline/feature-2-parts-reservation/`. `state.py` enforces it: exactly one level under `pipeline/`, named for the feature id, spec stem equal to the id, and the names `shared`, `features`, `decisions`, `rules`, `tests` are reserved.
- **Shared material** moved to `pipeline/shared/`: `agent-blueprint.md`, `memory-architecture.md`, `memory-audit-report.md`, `optimization-report.md`, `ai-use-log.md`, `token_cost_estimate.py` (CI runs the script from there).
- **Agents stay inside their own feature's workspace.** A dependency on another feature is read from its decision log.
- **Why:** three layout rules disagreed (docs, CLI default, Feature 2), and pipeline-wide documents sat inside Feature 2's folder, so a second feature could not be added cleanly.

## Decision: state machine fixes (2026-12-09)
- `init` accepts a *planned* spec path, because the requirements stage writes the spec; the first stage cannot complete until the file exists.
- `reopen-stage` sends a completed stage and everything downstream back to pending (attempt history kept, approvals and artifacts cleared). Before this, a defect found after a stage completed meant archiving the whole run.
- `relocate` records a workspace move made with `git mv` and rewrites the state's own paths, so the state file is never hand-edited. Used once, for Feature 2.
- `find` without `--workspace` still fails closed if any state file is unreadable; the Coordinator and docs now always pass `--workspace`.

## Decision: specialist failure protocol and registry check (2026-12-09)
- One protocol in `pipeline/orchestration.md` ("Specialist failure protocol") covers missing inputs, create versus revise, writing only named paths, command failures, a dirty working tree, and a final `STATUS: DONE|BLOCKED|FAILED` line. The Coordinator maps each result onto the state CLI.
- Agent changes: `ba-agent` refuses to overwrite a spec and allocates N from specs, decisions and workspaces; `architect-agent` has explicit create/revise modes and never edits an approved ADR; `design-review-agent` appends `## Round N` instead of erasing earlier rounds;
  `developer-agent` stops on missing inputs, keeps a `git status` baseline and has a two-attempt limit; `qa-agent` never overwrites an existing test; `bugfix` gained the same command allow-list and refusals as the developer.
- `spec-generation-skill` now includes user stories, numbered `AC-n` and `EC-n`, and dependencies; the ADR, plan, tests and validation results cite those ids. Existing specs are not renumbered.
- `pipeline/tests/test_registry_consistency.py` fails when a stage owner or participant has no agent file, is missing from the Coordinator's `Agent(...)` list, is superseded, lacks a Copilot counterpart, or when a document names a `pipeline/...` file that does not exist. It runs in CI.

## Known gaps, not changed
- `memory_pipeline/memory_store.sqlite3` is a tracked binary that changes on every run and is scoped by branch, not by feature; expect merge conflicts across feature branches.
- Write scopes and command allow-lists are instructions, not harness permissions. The final `git status` audit and, later, a `PreToolUse` hook are the controls.

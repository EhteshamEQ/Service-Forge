# Feature 2 — Decision Log

Decisions made while building Feature 2 (Parts Reservation) that later features may need to
retrieve. Source of truth: `pipeline/feature-2-parts-reservation/architecture-adr.md`. Approved by a human at the
design gate; verified by `pipeline/feature-2-parts-reservation/verification-report.md`.

## Decision: available quantity is derived, not stored
Available = on-hand minus ACTIVE reservation quantities, computed on every read. Release only
flips status to RELEASED, so stock cannot be restored twice. On-hand is never changed by
reserve or release.

## Decision: one lock around check and write
Reserve and release run inside a single lock in `MockDataStore` (`withPartsLock`); responses are
immutable views built inside the lock. Single application process only; multi-instance or
persistent deployment needs a new decision.

## Decision: behaviours the spec left open (human-accepted defaults)
- Duplicate submissions accepted as-is; no request ID, no idempotency.
- Reserving for a job that is not booked (not SCHEDULED) returns 409.
- Repeating a release returns 200 with no state change.
- List and release allowed for any existing job; only reserve requires a booked job.
  Cancelling a job does not release its reservations.
- Feature 1's unlocked job list is not hardened; Feature 2 uses a read-only copy-based
  `findJobStatus`.

## Decision: dispatcher MCP tool boundary (Session B3)
Source of truth: `pipeline/feature-2-parts-reservation/tool-design.md` (three design-review rounds, Ready), contract in
`tools/parts-stock-tool.md`, code in `tools/serviceforge_dispatch_mcp/`.
- The MCP server is a client of the backend: three tools (two reads, one write), two read-only resources, one prompt,
  stdio only. It never recomputes the 45-minute buffer; the backend does, via the additive read endpoint
  `GET /api/technicians/{id}/availability` (same overlap rule as `bookJob`).
- Parts are identified by the existing numeric `partId` (no SKU field added); technician skill matching is dropped
  because no skills exist in the model.
- `reserve_part_for_job` is guarded by server-side limits (default 5 units per call, 10 units per server process,
  taken atomically before the POST) and is never retried; a timeout after sending is reported as an unknown outcome.
  The host must prompt the human before calling it. Per-reservation judgment and any global quota belong to B4.

## Decision: reservation critic and guardrails for the MCP write (Session B4)
Source of truth: `pipeline/feature-2-parts-reservation/security-design.md` (three design-review rounds, Ready), rule `pipeline/rules/job-notes-injection-guardrail.md`, risk and go/no-go
`pipeline/feature-2-parts-reservation/risk-assessment-report.md`, code `tools/serviceforge_dispatch_mcp/.../critic.py`.
- Job notes enter only through an optional `jobNotes` argument (no backend notes field exists). They are screened best-effort (INJ-01..06) and deterministically for length and hidden
  characters (INJ-07), never echoed, stored, logged or sent to the backend. Omission is a known bypass; production must store notes on the job and read them server-side.
- The critic is deterministic and fail-closed: it re-reads the job's reservations (one GET) and blocks duplicates (DUP-01) and per-job overflow (CAP-01, default 5 units) under an
  in-process per-job lock, so parallel calls cannot both pass. Stock stays the backend's job (no STK rule). A block costs no budget and makes no write; three blocks lock writes
  until restart. A read-only profile (`SERVICEFORGE_READ_ONLY`) refuses writes.
- Human confirmation stays a separate, host-side gate. Token ceilings (soft 12,000 / hard 15,000 cumulative input tokens, 16 calls) are host-side and not built.
- Verdict: conditional GO for the mock/training environment, NO-GO for production (see the risk report).

## Feature 1 dependency
The 45-minute travel buffer (`pipeline/decisions/feature-1-decisions.md`) is unchanged.

## Decision: pipeline hardening after B4 (developer role, planning stage)
- **Implementation stage hardened in place.** `developer-agent` now names its exact inputs, an allow-listed command set, a refusal list, and a checkable zero-deviation rule: its report must contain
  a traceability table (each new or changed public class and method mapped to an ADR line or plan task) and a FLAGS list; where the design is silent it stops and flags instead of inventing.
  The command allow-list is an instruction audited by the final `git status`, not a harness-enforced permission. No second implementer agent was added: `stages.json` has one owner per stage.
- **New `planning` stage.** `architect-agent` derives `implementation-plan.md` from the *approved* ADR (after the human design gate), `design-review-agent` checks it against the ADR (`plan-check.md`),
  and `implementation` now depends on `planning`. Reason: Feature 2's plan was drafted next to the ADR and went stale when the review changed the ADR; the plan previously had no owner.
- **Deferred:** the standalone implementer-agent home task (`home_task_implementation_agent.md`: sandbox run, transcripts, deviation audit). It is referenced by no later session; revisit if the mentor requires it.
- **Open item for the human:** ADR line 41 lists the reserve checks as "find the part, find the job status", while shipped `PartsReservationService.reserve` looks up the job first. They differ only when both
  ids are unknown (which 404 message wins). Either the ADR line or the code should be aligned; changing an approved ADR needs human approval, so neither was edited.

## Decision: verification layer proven and optimized (Session C1)
- **`qa-agent` owns the verification stage** (`stages.json`); `tester-agent` is a tombstone pointing to it. It writes tests only for the gaps in `pipeline/feature-2-parts-reservation/test-plan.md`, runs the suites, and reports every criterion against a
  passing test with verbatim output (`validation-results.md`). Tests added: 32 Java (service-level unit layer, Feature 1 isolation, JSON contract) and 4 Python (chained flow with the injection bypass). Totals: backend 103, MCP 95, pipeline and memory 28.
- **Rules load just in time:** every rule starts with an `Applies to:` line and agents load only matching rules. The spec template has one source (`spec-generation-skill`). Evidence and the six rejected candidates are in `optimization-report.md`.
- **Automatic run:** `.github/workflows/c1-verify.yml` runs all suites on push and pull request (parsed, not yet run). No `PostToolUse` hook was added (decision: no local settings change).
- **Open items for the human:** the ADR-versus-code check-order item from the pipeline-hardening decision above; the B4 live smoke (gate G10).

## Decision: Coordinator can dispatch `qa-agent` (post-C1 fix)
- **Coordinator allow-list fixed.** `.claude/agents/pipeline-coordinator.md` now lists `qa-agent` (replacing `tester-agent`) and `reservation-critic-agent`, whose spec already says the Coordinator supplies its packet. Agent definitions load at session start, so a fresh `claude --agent pipeline-coordinator` session is needed.
- **`qa-agent` generalised.** It takes the spec path, workspace and criteria from the Coordinator's task prompt, drafts `<workspace>/test-plan.md` when none exists (flagged for a human), and writes `<workspace>/validation-results.md`, which the Verification stage lists as its output.
  Before this, no stage produced `test-plan.md`, and the agent's write scope contradicted its stage output.
- **Left as is:** Feature 2's `pipeline-state.json` (completed run; still shows `tester-agent` and no `planning` stage, and the state CLI forbids hand edits); cosmetic `tester` wording in old tests and `test_state.py`.
- **Still instruction-only:** `qa-agent` and `developer-agent` write scopes and command allow-lists are not harness-enforced. C2's `PreToolUse` hook is the place to enforce them.

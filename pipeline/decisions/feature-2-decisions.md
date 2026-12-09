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
  passing test with verbatim output (`validation-results.md`). Tests added: 32 Java (service-level unit layer, Feature 1 isolation, JSON contract) and 4 Python (chained flow with the injection bypass). Totals at C1: backend 103, MCP 95, pipeline and memory 28 (superseded by the C2 entry below; current numbers are in `validation-results.md`).
- **Rules load just in time:** every rule starts with an `Applies to:` line and agents load only matching rules. The spec template has one source (`spec-generation-skill`). Evidence and the six rejected candidates are in `optimization-report.md`.
- **Automatic run:** `.github/workflows/c1-verify.yml` runs all suites on push and pull request (parsed, not yet run). No `PostToolUse` hook was added. (The "no local settings change" part is superseded by C2: `.claude/settings.json` now carries one `PreToolUse` hook.)
- **Open items for the human:** the ADR-versus-code check-order item from the pipeline-hardening decision above; the B4 live smoke (gate G10).

## Decision: Coordinator can dispatch `qa-agent` (post-C1 fix)
- **Coordinator allow-list fixed.** `.claude/agents/pipeline-coordinator.md` now lists `qa-agent` (replacing `tester-agent`) and `reservation-critic-agent`, whose spec already says the Coordinator supplies its packet. Agent definitions load at session start, so a fresh `claude --agent pipeline-coordinator` session is needed.
- **`qa-agent` generalised.** It takes the spec path, workspace and criteria from the Coordinator's task prompt, drafts `<workspace>/test-plan.md` when none exists (flagged for a human), and writes `<workspace>/validation-results.md`, which the Verification stage lists as its output.
  Before this, no stage produced `test-plan.md`, and the agent's write scope contradicted its stage output.
- **Left as is:** Feature 2's `pipeline-state.json` (completed run; still shows `tester-agent` and no `planning` stage, and the state CLI forbids hand edits); cosmetic `tester` wording in old tests and `test_state.py`.
- **Still instruction-only:** `qa-agent` and `developer-agent` write scopes and command allow-lists are not harness-enforced. C2's `PreToolUse` hook is the place to enforce them.

## Decision: independent review stage and secrets gate (Session C2)
- **New `review` stage** (`stages.json`, owner `review-agent`, read-only, human gate). It loads `.claude/rules/review-checklist-rule.md` (five areas, 39 item ids, Pass / Fail / Needs Human Decision) before reading code and recommends Ship or No-Ship; a human owns the call.
  Reports: `docs/reviews/feature-2-parts-reservation-review-run1.md`, `-run2.md`. The review is invoked explicitly; Feature 2's run state predates the stage and does not contain it.
- **Secrets are caught deterministically.** `pipeline/shared/secrets_scan.py` (stdlib stand-in for gitleaks; no entropy scan) runs as a `PreToolUse` hook on `Edit|Write` (`.claude/settings.json`, `.claude/hooks/secrets_guard.py`), at commit time (`.githooks/pre-commit`, activated by the human with `git config core.hooksPath .githooks`) and in CI. The hook is an early warning only: a write made through Bash bypasses it. Review reads `docs/reviews/secrets-scan-result.json` and never re-runs the scan.
  This supersedes the C1 note "no local settings change". Totals in the C1 entry are superseded by `validation-results.md` (backend 115, MCP 98, pipeline and memory 39).
- **Run 1 found 9 real defects; all that could be fixed were, with regression tests:** raw caller input echoed in 404 bodies (now capped at 80 characters, `dto/RequestText`), the documented CORS property was ignored (now read, PUT and DELETE dropped from the mapping, unlisted origin gets 403), the backend listened on all interfaces (now `server.address=127.0.0.1`), the MCP per-job lock table never shrank (now reference-counted `JobLocks`),
  Angular job loading and the quantity message were duplicated (now shared), and stale counts and a contradictory tool contract were corrected.
- **Accepted by the human on 2026-12-09 for the mock/training environment (risk register):** T-8 unbounded in-memory reservation list, C-5 floating CI versions and old framework versions (no commit SHAs could be looked up offline), T-9 direct REST writes by agents with Bash bypass the MCP critic (the B4 scope was "MCP-server gate only"). All three must be revisited before production.
- **Run 2 verdict was No-Ship** (4 Fails: stale validation evidence, T-9 not recorded, stale decisions, no traceability table). Those are addressed in this entry, `validation-results.md` and `traceability.md`.
- **Open decisions for the human** (Needs Human Decision in the reports): AC-08 whether the B3/B4 additions belong to Feature 2's spec, SEC-02 authentication for the mock environment, SEC-05 technician names in the dispatch brief, CMP-01 whether the MCP availability read counts under the 45-minute-buffer rule, CMP-06 re-confirming the verification gate on the qa-agent evidence, DSN-01 the ADR-versus-code check order.
- **Not done:** gitleaks or trufflehog, GitHub push protection (a repository setting), the live backend smoke (gate G10), enforcement of agent Bash allow-lists by the harness.
- **Ratified by the human on 2026-12-10:** the hardening that had no design line (client loopback-only check, 1 MB response cap, no redirects, no proxy, `MAX_ID` bound, INJ-04 bulk limit of 50, 6 fraction digits on input windows) and the run-1 fix elements (`RequestText`, the CORS property, `server.address`, `JobLocks`, the shared quantity message, Angular reuse of `TechnicianService`) are approved additions to the B3/B4 design. Element-by-element: `pipeline/feature-2-parts-reservation/traceability.md`, section 'Ratification'.


## Decision: review stage converges in two rounds (post-C2 optimisation, 2026-12-10)
- The `review` stage allows **2** revision rounds (`maxReviewRounds` in `pipeline/stages.json`); a third is refused by `state.py` and goes to the human. Rounds between the first and the final review are **delta re-reviews** (previous report plus a change list from `review_delta.py`); the first and final reviews stay fully independent.
- Mechanical documentation checks are a script (`pipeline/shared/doc_consistency.py`, run with `--strict-counts` at review time) and the reviewer reads its result file. Reports are saved from the subagent transcript by `pipeline/shared/save_review_report.py`; `review-agent` stays read-only.
- Checklist severity and tie-breaks (Blocking versus Hygiene; a gap only a human can close is Needs Human Decision) are in `.claude/rules/review-checklist-rule.md`. Measured effect and limits: `pipeline/shared/ai-use-log.md`, section "Optimising the review stage after C2".

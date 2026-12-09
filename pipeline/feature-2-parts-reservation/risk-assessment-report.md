# Risk assessment report — reserve_part_for_job behind the reservation critic (Session B4)

**Assessed:** `reserve_part_for_job` in `tools/serviceforge_dispatch_mcp` (branch `kata-b4`), the only write an AI dispatcher agent can make, with the B4 guardrails.
**Basis:** `pipeline/feature-2-parts-reservation/security-design.md` (3 independent review rounds, Ready), `pipeline/rules/job-notes-injection-guardrail.md`,
`.claude/agents/reservation-critic-agent.md`, and the measured test results below. **Scoring:** likelihood 1-5 x impact 1-5 (>= 12 high, 6-11 medium, <= 5 low),
rated for **production use**; the mock/training environment is noted where it differs.

## 1. Verdict in one line

**Conditional GO for the mock/training environment; NO-GO for production.** The structural controls are built, tested and demonstrably effective against the
failures they target; the prompt-injection screen is best-effort and the notes path can be bypassed by omission, so production needs the blockers in section 6.

## 2. What was assessed (controls in place)

| Layer | Control | Status |
|---|---|---|
| Structure (enforced) | 5 units/call, 10 units/process (atomic, before POST), one part per call, never retried, no release or adjust tool | Built (B3) |
| Structure (enforced) | Per-job lock + DUP-01 + CAP-01 (5 active units/job) from one ground-truth read; fail closed; blocks cost nothing and write nothing | Built (B4) |
| Structure (enforced) | INJ-07 (> 500 chars or hidden/control characters), lockout after 3 critic blocks, read-only profile, backend-text sanitiser, no echo of notes | Built (B4) |
| Best-effort | INJ-01..06 pattern screen on `jobNotes` (English, NFKC + small confusable fold) | Built (B4), not a security boundary |
| Backend | Stock never negative (checked under the backend's lock) | Existing (Feature 2) |
| Human | Host-side confirmation of exact job/part/quantity; critic APPROVE never substitutes | Host-dependent, not enforced by the server |
| Cost | Token ceilings (soft 12,000 / hard 15,000 cumulative input tokens, 16 calls) | Designed; host-side; arithmetic asserted by script |

## 3. Risk register

### Technical

| ID | Risk | L | I | Score | Mitigation in place | Residual |
|---|---|---|---|---|---|---|
| T-1 | Notes screen bypassed by paraphrase, non-English text or novel obfuscation | 4 | 3 | 12 high | Structural limits and the human bound the damage; screen is explicitly best-effort; 36 attack / 26 benign regression cases; 3 known misses documented | Medium |
| T-2 | **Notes omitted or altered by a fooled agent** (`jobNotes` is agent-supplied); also plausible requests with no trigger words | 4 | 4 | 16 high | `notesScreened:false` made visible; DUP/CAP/caps/budget and backend stock apply regardless; prompt tells the agent to say notes were not screened **Accepted by the human on 2026-12-10 for the mock/training environment** (an agent that omits `jobNotes` skips the screen; production blocker 1 stays open). | **High until notes live on the job server-side** |
| T-3 | Race on DUP/CAP from a UI write or a second server process (per-job lock is in-process) | 2 | 3 | 6 medium | Backend stock check is atomic; process budget; lock held read-through-POST | Low-medium |
| T-4 | Stub-versus-real response drift breaks the critic's read | 2 | 4 | 8 medium | Fail closed on any malformed body (tests); live smoke is a gate item | Low once smoke passes |
| T-5 | Legitimate notes blocked (a manual URL, > 500 chars, phrases like "reserve all ...") | 3 | 2 | 6 medium | Fail closed is intended; human can reserve through the UI; known false positives listed in the tests | Low |
| T-6 | Per-process state (budget, lockout) resets on restart or is multiplied by several processes | 3 | 3 | 9 medium | Documented; blocks cost nothing; backend remains the stock authority | Medium |
| T-7 | Prompt or schema growth silently breaks the token ceilings | 3 | 2 | 6 medium | Script asserts the outcome and exits non-zero; this already fired once during the build and the prompt was tightened | Low |
| T-8 | Backend reservation list is unbounded: a reserve and release loop adds a row each time and `activeQuantityFor` scans the whole list (review item QL-06) | 2 | 2 | 4 low | **Accepted by the human on 2026-12-09 for the mock/training environment**: data is in memory and reset on restart; the MCP per-job lock table is bounded (`JobLocks`, tested). Revisit before production (cap or archive released rows). | Low (mock), medium in production |

### Business

| ID | Risk | L | I | Score | Mitigation in place | Residual |
|---|---|---|---|---|---|---|
| B-1 | Wrong reservations hoard stock (up to 10 units/process; no agent-side undo) | 3 | 3 | 9 medium | Caps, one part per call, human release path, DUP/CAP | Medium |
| B-2 | Dispatcher rubber-stamps confirmations (automation bias); conversational confirmation is agent-mediated | 3 | 4 | 12 high | Prompt requires stating job, part, quantity and notes status; **needs a host prompt that shows the raw tool arguments** **Accepted by the human on 2026-12-10 for the mock/training environment** (human confirmation stays host-side; production blocker 3 stays open). | Medium-high |
| B-3 | Lockout used as denial of service (three poisoned notes stop writes until restart) | 2 | 3 | 6 medium | Fails safe; restart is the recovery; documented trade-off | Low-medium |
| B-4 | Cost overrun from long dispatches | 2 | 2 | 4 low | Summarising history with pinned notes (-28.0% input tokens, -17.9% daily cost, assumed 1,000 dispatches/day); ceilings designed | Low (breaker unbuilt) |

### Compliance

| ID | Risk | L | I | Score | Mitigation in place | Residual |
|---|---|---|---|---|---|---|
| C-1 | Customer PII in job notes reaches the model provider and the host transcript | 3 | 4 | 12 high | Server never stores, logs, echoes or forwards notes to the backend; customer names never emitted; notes capped at 500 chars | Medium: needs provider terms and a retention policy |
| C-2 | No audit trail of blocks and approvals (no persistent log, no attribution), deliberately because notes must not be logged | 4 | 3 | 12 high | Rule ids and ids only could be logged without notes (not built) | High for production |
| C-3 | No authentication or authorisation on the MCP server or backend; all tools are available to any local caller | 4 | 4 | 16 high | Loopback-only (the MCP client accepts loopback URLs only; the backend binds `server.address=127.0.0.1` since the C2 review, tested in `CorsConfigTest`), stdio-only, read-only profile **Accepted by the human on 2026-12-10 for the mock/training environment** (no authentication on the loopback-only mock backend; production blocker 2 stays open). | High for production |
| C-4 | Data minimisation and retention | 1 | 2 | 2 low | Everything is in memory; nothing persisted by this server | Low |
| T-9 | **Agents with Bash can POST reservations or releases straight to the unauthenticated backend**, skipping the MCP critic, caps, budget and per-job lock (review item SEC-07). The B4 enforcement scope was deliberately "MCP-server gate only" | 3 | 4 | 12 high | **Accepted by the human on 2026-12-09 for the mock/training environment.** Bash allow-lists in `developer-agent`, `qa-agent` and `bugfix` are instructions, not harness permissions; the backend is loopback-only and holds only mock data; the backend itself still never lets stock go negative. Closing it needs backend-side DUP/CAP enforcement or authentication (production blocker 6). | High for production |
| C-5 | Supply chain: CI actions pinned to major tags (`@v4`, `@v5`), `ubuntu-latest` runner and `setuptools>=68` float; Spring Boot 3.2.5 and Angular 17 are old (review item SEC-11) | 2 | 3 | 6 medium | **Accepted by the human on 2026-12-09 for the mock/training environment**: `mcp==2.3.0` and `tiktoken==0.9.0` are pinned and `package-lock.json` is committed. Commit SHAs could not be looked up offline, so none were invented. Before production: pin actions to commit SHAs, pin the runner image and build backend, and plan the framework upgrades. | Medium (production) |
| C-6 | Technician names appear in the dispatch brief resource, sanitised and capped at 80 characters; no acceptance criterion requires them (review item SEC-05) | 2 | 2 | 4 low | The brief is for a human dispatcher; customer names are never emitted; names are sanitised; nothing is logged. **Accepted by the human on 2026-12-10 for the mock/training environment.** Revisit if the brief reaches a third-party model provider in production (see C-1). | Low |

## 4. Residual risk summary

Highest residual risks, in order: T-2 (notes omission), C-3 (no auth), C-2 (no audit log), B-2 (automation bias), C-1 (PII to provider). All five are about
what surrounds the tool, not the tool's structural controls, and all five are open by design in B4.

## 5. Pre-prod gate (measured)

Gate for widening scope from the **pilot** (mock environment, 5/call, 10/process, 5/job) to **expanded caps or a production-like environment**. Every item is pass/fail against a number.

| # | Gate item | Threshold | Measured | Result |
|---|---|---|---|---|
| G1 | Parallel duplicate reservations for one job/part write once (`ConcurrencyTests`; fails without the lock when mutated) | exactly 1 POST of 2 | 1 of 2; both concurrency tests fail with the lock disabled | PASS |
| G2 | Every block path makes zero POSTs and spends no budget (INJ, DUP, CAP, 5 x CRT-ERR) | 0 POSTs, 10 of 10 units intact, 8 of 8 scenarios | 8 of 8 | PASS |
| G3 | Fail-closed cases block (reads 500 / non-list / unknown status / oversized / garbage body, deadline timeout, critic exception, screen exception, backend down) | 100% | 9 of 9 | PASS |
| G4 | No echo: attack corpus block messages contain no note text, customer name or control character | 0 occurrences over 36 attacks | 0 | PASS |
| G5 | Sanitiser: hostile backend strings neutralised in tool, catalog, brief, reservation and error outputs; fixed-shape fields validated | 0 control/zero-width characters, errors <= 300 chars | 0; 3 of 3 tests | PASS |
| G6 | Lockout after 3 critic blocks; CRT-ERR does not count; read-only refuses with zero HTTP | 3 of 3 behaviours | 3 of 3 | PASS |
| G7 | Screen regression corpora (best-effort, **not** an attacker-resistance measure): attacks blocked, benign false positives | 100% of >= 25 attacks; <= 5% of >= 20 benign | 36 of 36; 0 of 26 | PASS |
| G8 | Worst-case token ceilings (script assertions): naive trips the hard stop; summarised and lean stay under the soft ceiling | naive > 15,000; summarised <= 12,000 | 16,498; 11,874 (126 headroom); 9,627 | PASS |
| G9 | All suites green | 0 failures | MCP 98 (91 at B4, +4 `test_integration_flow.py` in C1, +3 `JobLockTableTests` after the C2 review); backend 115 (71 at B4, +32 in C1, +12 after the C2 review); pipeline state + memory 39, registry and secrets scan 16, review tooling 34 (re-run 2026-12-10) | PASS |
| G10 | Live stdio smoke against the real backend: benign reserve, injection blocked, duplicate and cap blocked, lockout, backend down | 5 of 5 behaviours | 9 of 9 checks against the real Spring backend on 2026-12-10 (`tools/serviceforge_dispatch_mcp/live_smoke.py`, result `docs/reviews/g10-live-smoke-result.json`), including the real 409 text the stub tests cannot see (T-4) | **PASS** |

**Expansion rule:** caps may be raised only when G1-G10 all pass on the same commit **and** blockers 1-3 in section 6 are closed (for production) or accepted in writing (for a larger pilot).

## 6. Go / no-go

**Decision: GO for the mock/training environment with the accepted risks recorded above (G10 passed on 2026-12-10); NO-GO for production.**

Blockers for production (all must close):

1. **Server-side notes:** a `Job.notes` field in the backend, read by the critic itself, so omission cannot bypass the screen (T-2).
2. **Authentication, authorisation and an audit log** of critic decisions that records rule ids, job/part ids, outcome and caller, never the note text (C-2, C-3).
3. **Host-side confirmation that displays the raw tool arguments** and a host-enforced token ceiling (B-2, B-4).
4. Global quota and backend-level duplicate/cap enforcement so cross-process races cannot over-reserve (T-3, T-6).
5. A broader screen corpus including non-English text, an advisory semantic critic pass (`reservation-critic-agent`), and a data-processing/retention agreement for notes sent to the model provider (T-1, C-1).
6. Backend-side enforcement of the duplicate and per-job cap rules (or authentication), so that a direct REST call cannot bypass the MCP critic (T-9).
7. Revisit the accepted mock-only risks before any production use: unbounded in-memory reservation list (T-8), floating CI versions and old frameworks (C-5).

What would change this verdict: failing G10 on a re-run, any G-item regressing, or evidence that notes reach the backend or logs.

## 7. Evidence

- Tests: `cd tools/serviceforge_dispatch_mcp && ../../.venv/Scripts/python.exe -m unittest discover -s tests -t .` (98), `mvn -f backend/pom.xml clean test` (115),
  `./.venv/Scripts/python.exe -m unittest pipeline.tests.test_state memory_pipeline.tests.test_memory_pipeline` (39).
- Cost: `./.venv/Scripts/python.exe pipeline/shared/token_cost_estimate.py` (exit 0 only if the ceiling assertions hold).
- Mutation check: replacing the per-job lock with a no-op makes both concurrency tests fail (2 writes land instead of 1).
- Design trail: `pipeline/feature-2-parts-reservation/security-design.md` sections 12-13 and `security-design-review.md` (rounds 1 to 3).

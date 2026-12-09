# Optimization report — Feature 2 pipeline (Session C1, Kata 1)

**Scope:** the factory (agents, skills, rules, docs, the verification layer), not the Feature 2 product code. **Method (slides S25):** measure first, let an agent critique the artifact set as a *candidate generator*,
then judge. Each kept change is written CHANGE -> BECAUSE -> EFFECT with a number you can re-measure. Every change is doc or instruction level and was followed by a re-run of all suites (103 backend, 95 MCP, 28 pipeline
and memory; `validation-results.md`). "AI proposes, I decide": 8 generator candidates were received; 3 optimizations and 1 group of bug fixes were kept, 6 candidates were rejected, 1 is blocked on you.

## 1. Baseline (measured, cl100k_base tokens; commands in the last section)

| Item | Measured |
|---|---|
| Rules loaded by `developer-agent` on every run (3 files, all in full) | 1,250 tokens (guardrail 678, memory 472, booking 100) |
| Always-on project text: `AGENTS.md` / `CLAUDE.md` / `orchestration.md` | 949 / 511 / 2,973 tokens |
| BA agent + spec skill, loaded together by a BA run | 549 + 457 = 1,006 tokens; the spec template was embedded in **both**, with different wording |
| Verification feedback: the three Spring-context Feature 2 test classes (24 tests, `@DirtiesContext`) | 7.45 s of 8.30 s total backend test time (`PartsReservationApiTest` alone 6.52 s for 20 tests) |
| Stale `tester` references in live files | 7 lines |

## 2. Optimizations kept

### O1. Load rules just in time (efficiency)
- **CHANGE:** each file in `pipeline/rules/` now starts with an `Applies to:` line; `developer-agent` (and the bugfix inputs) Grep that line and Read only the rules whose scope matches the task, instead of loading every rule.
- **BECAUSE:** a booking-conflict task was paying for the job-notes guardrail (678 tokens) and the memory retention rule (472) on every run. Rule count only grows.
- **EFFECT (measured):** rules loaded per run, before 1,250. After: a 120-token lookup plus the matching rule. Scheduling or booking task: **245 tokens (-80%)**. Reservation-path task: **819 (-34%)**. Memory change: **603 (-52%)**.
- **Cost and risk:** the lookup itself is 120 tokens, and a rule is skipped if its scope line is wrong. Mitigation: scope lines are one specific sentence, and the bugfix agent can still add a rule when a bug exposes an invariant. The instruction is not
  live until a fresh session (an edited agent definition is not reloaded), so the effect is measured on the files, not yet observed in a run.

### O2. Two-layer verification: a fast unit layer before the Spring layer (performance)
- **CHANGE:** the qa-agent added pure-JUnit tests that need no Spring context (`PartsReservationServiceUnitTest`, `Feature2IsolationTest`, `ContractShapeTest`: 32 tests), to be run first; the 24 Spring-context tests stay as the integration layer.
- **BECAUSE:** every acceptance-criterion check was an HTTP test that rebuilds the Spring context after each method (`@DirtiesContext`), so a one-line logic mistake costs 7 to 9 s to find, and nothing tested the service logic on its own.
- **EFFECT (measured):** the 32 unit-layer tests ran in **0.14 s** (0.057 + 0.039 + 0.041), about **4 ms per test**. The 24 Spring-context tests took 7.45 s in the baseline run and 9.20 s in the latest, about 0.31 to 0.38 s per test: roughly
  **70x to 90x faster per test**, and AC-1..6 plus the isolation rules are checked in a fraction of a second before the slow layer runs.
- **Cost and risk:** the unit layer duplicates AC logic coverage at service level (not HTTP mapping), so the Spring tests are kept, not removed. Wall-clock for the whole suite did not drop (it grew by 0.14 s); the gain is feedback speed.

### O3. One source for the spec template (reuse and quality)
- **CHANGE:** the spec template now lives only in `spec-generation-skill`; `ba-agent.md` points at it instead of embedding a second copy. The stronger wording from the agent's copy was merged into the skill first.
- **BECAUSE:** the same template existed in two places with different wording ("a NAMED decision" vs "a named decision", fuller guidance for Out of scope and Definition of Done in one copy only). Two copies drift, and a BA run loaded both.
- **EFFECT (measured):** copies 2 -> 1; BA agent 549 -> **427 tokens (-22%)**; agent plus skill loaded together 1,006 -> **926 (-80, -8.0%)**; a mechanical check shows all 8 template elements are preserved (0 missing).
- **Risk:** the BA agent was not re-run (an edited definition is not live), so behaviour is unproven beyond the structural check. Judged safe because content moved, it was not reworded away.

### Q. Bug fixes the generator found (quality lens)
- **CHANGE / BECAUSE:** stale and contradictory instructions: always-on `AGENTS.md` still said "BA -> Developer -> Tester" and listed one rule; several role files said "tester agent"; the spec skill told the QA agent to fill the spec's artifact list while `qa-agent.md` forbids editing the spec;
  the critic agent has read-only tools but said it reads the backend itself.
- **EFFECT (measured):** live stale `tester` lines **7 -> 1**; 2 contradictions removed (the artifact-list owner is now the developer, QA results go to `validation-results.md`; the critic receives the reservations in its packet and rejects with `CRT-ERR` if they are absent);
  duplicated scope sentence removed from two rules. These are correctness fixes, not savings: `AGENTS.md` grew **949 -> 981 tokens** (+32) and `bugfix.md` 605 -> 627.

## 3. Rejected (with the reason; this is the Show & Tell answer)

| Candidate | Why rejected |
|---|---|
| **Split `orchestration.md` (14 KB, about 45% not routing) into on-demand files** (largest possible saving, about 40% of Coordinator load) | **Headline rejection.** I cannot prove the Coordinator still applies the memory and critic rules once they move, and `orchestration.md` must stay in sync with `stages.json` with no check. A reworded or relocated instruction that silently stops a check is exactly the gold-plating trap (slide S7). Revisit with a Coordinator regression test first. |
| Drop the 1,498 characters of MCP output schemas (saves 2,247 tokens per dispatch, $6.74/day at the assumed volume) | Changes the B3 tool contract and the tests that pin it; not provable safe in this session ("never one you can't yet prove"). |
| Replace `@DirtiesContext` with a store reset (generator candidate 8) | O2 gives the same feedback speed without touching 22 passing tests; the id sequences are not reset by `seed()` and the seed uses `now()`, so a missed field passes alone and fails in order. |
| Generalise `qa-agent` to take paths from the Coordinator and move its confirmed-file list out (candidate 4) | Speculative until a second feature exists, and the file list is the narrow-scope guard the home task requires in the agent. |
| Short-circuit and parallelise the dispatch brief fetches (candidate 7) | At seed scale (3 technicians, 1 afternoon job) there is nothing to save, it changes a tested path, and caching the critic's reservation read is forbidden (it reopens the duplicate/cap race). |
| Blanket "dedupe agents against their skills" | Measured overlap is 0 to 0.4% in 5 of 7 pairs; only the BA template was real, which is O3. |

## 4. Found, not fixed (needs you)

**Coordinator cannot dispatch the verification owner** (generator candidate 1, a real bug). `.claude/agents/pipeline-coordinator.md` line 4 allows `Agent(..., tester-agent, ...)`, but `stages.json` now names `qa-agent`. The one-line change was blocked
as a tool-permission edit, so it is yours: replace `tester-agent` with `qa-agent` in that list. Until then the Coordinator cannot start the verification stage by itself. A 10-line test that checks every owner and participant in `stages.json`
appears in that allow-list would have caught it; it is worth adding once the line is fixed (it would fail today).

## 5. Prior art already applied (not claimed as C1 work)

The B4 dispatch-prompt trim (1,517 -> 1,172 characters, prompted by a failing ceiling assertion) and removing the critic's duplicate stock check.

## 6. Re-measure commands

Token counts: `tiktoken` `cl100k_base` over the named files (inline script in this session). Test timing: `backend/target/surefire-reports/TEST-*.xml` after `mvn -f backend/pom.xml clean test`. Stale references:
`grep -rniE "tester" AGENTS.md CLAUDE.md pipeline/orchestration.md pipeline/stages.json .claude .github pipeline/features pipeline/rules` excluding the tombstone files. Suites: see `validation-results.md`.

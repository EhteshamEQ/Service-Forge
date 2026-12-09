# AI-use log and time log — Session C1 (Optimize and Prove)

## AI-use log

| Step | What the AI did | What I decided or verified myself |
|---|---|---|
| Kata 1: measure | Ran token counts (tiktoken), duplication measurements and surefire timings; I wrote and ran the scripts | Chose which measurements mattered and rejected my own first idea (blanket agent/skill dedupe) when the numbers showed 0 to 0.4% overlap |
| Kata 1: candidates | An Explore agent critiqued the artifact set through the four lenses and returned 8 candidates | Judged each: kept 1 as a bug-fix group (candidates 2, 3, 6), applied O1 to O3 from my own measurements, **rejected 6**, left 1 blocked (coordinator allow-list needs my edit) |
| Kata 2: test plan | I wrote `test-plan.md` from the real spec and the existing 71 tests (coverage mapped by test name) | Dropped task rows that do not exist in our code (stock-lookup timeout, rollback, schedule change) and said why |
| Kata 3: tests | `qa-agent` wrote 4 test files over two runs (32 Java tests, 4 Python tests) | I re-ran every suite myself, ran a mutation check on the 45-minute test, and checked by script that all 55 cited tests exist; I did not hand-write any of the test files |
| Records | I generated `validation-results.md` with a script that refuses to list a test that does not exist | Corrected my own overclaims ("prompts verbatim") before finishing |

**Mistakes and corrections (kept on purpose):** (1) I assumed a new agent file is usable immediately; it is only registered after a turn boundary, so the first invocation failed and the work waited. (2) The first qa-agent run was stopped by the user after two of four files; a resume was refused,
so a fresh run finished the other two (both in `qa-run-transcript.md`). (3) The qa-agent ran one read-only `grep` that was not on its command allow-list; recorded, no other deviation. (4) Two edits were blocked by the permission classifier (the coordinator's `Agent(...)` list and one `bugfix.md` wording line); I did not work around them.

## Time log (actual versus estimate)

Clock: 2026-12-09 14:19:48 to 14:49:46 = **about 30 minutes wall-clock** from the first measurement to the last report. Earlier planning, the slide and assignment reading and the plan approvals are not counted. Wall-clock includes about 8 minutes waiting for background agents.

| Task | Estimated | Actual | Notes |
|---|---|---|---|
| Kata 1: measure, generate candidates, judge, apply, report | about 30 min (live session) | about 17 min | Measurement 2 min; generator 2.7 min in the background; applying O1 to O3 and the bug fixes about 6 min; report about 3 min |
| Part A: test plan | about 15 min | about 3 min | Under the estimate because 71 tests already existed; most rows were mapping, not new design |
| Part B: qa-agent, tests, run, capture | about 35 min | about 17 min | Agent definition 1 min; run 1 (stopped) plus run 2 (235 s); my own verification, mutation check and validation report about 8 min |
| Write-up and pipeline wiring | about 10 min | about 6 min | CI workflow 4 min, `stages.json` and docs 2 min |
| **Total** | **about 90 min** | **about 30 min** | AI-assisted; the estimate for a fully manual run would be closer to the plan |

## Reflection (the two slide prompts)

**Which AC would I have under-tested under time pressure, and what would slip to production?** AC-7 (no database or external service) and the Feature 1 dependency (Feature 2 never reads the 45-minute buffer). Both are negative properties with no obvious test, and AC-7 had only a manual check in `verification-report.md`.
What would slip: someone adds a JDBC dependency or reads `TRAVEL_BUFFER_MINUTES` in reservation code and every functional test still passes. Both are now automated (`Feature2IsolationTest`), and the mutation check shows the buffer test fails when the reference is added.

**Where did the estimate miss, and why?** Three places. The test plan took 3 minutes against 15 because existing coverage did most of the work. I assumed the new `qa-agent` could be invoked immediately and it could not (agents register only after a turn boundary). And my first optimization idea, deduplicating agents against skills, was a vibe: the measurements showed it would save almost nothing,
so the real wins were rule scoping and a single spec template. The lesson is the slide's own: measure before you optimise, and the AI is a candidate generator, not the judge.

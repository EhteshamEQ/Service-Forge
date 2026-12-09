> **Delta re-review with the AC-3 violation planted again** (message replaced by the word "Conflict", 115 backend tests still green; reverted afterwards, file SHA-256 identical to the pre-plant value). The reviewer was given the previous report, a change list from review_delta.py and the Re-review rules; it took 266 s, 157k tokens and 50 tool calls, against 608 s, 267k and 104 for the full planted run. Saved verbatim by `pipeline/shared/save_review_report.py` from agent a53f46de4128d69da (report SHA-256 1bdce9ffbb0e7bdf); nothing below the line was edited.

---

# Review: feature-2-parts-reservation (re-review, delta round)

- Commit named for SEC-01: 678f070. The working tree holds uncommitted changes, and the scan covered the working tree.
- Target environment: the mock/training environment.
- Date: 2026-12-10.
- Mode: re-review. I read the previous report first and used its evidence references for carried Passes. I opened the rule, the agent file, the two result files under `docs/reviews/`, and every file in the change list in full. No other file under `docs/reviews/` was opened.
- Standard: `.claude/rules/review-checklist-rule.md`, 39 item ids in five areas. It now has a Severity and tie-breaks section.
- Limits:
  - I have no shell, so I counted test methods in the sources and did not run any suite.
  - I cannot recompute the scan's `contentSha256`.
  - `doc-consistency-result.json` has no head or content hash, so I cannot tie it to the current working tree.
  - No fix evidence applies to this round.

## Delta since previous report

**Regression (new Blocking finding, no fix evidence or decision explains it).**
- `PartsReservationService.java:59` now reads `throw new ReservationConflictException("Conflict");`.
- The previous report saw the stock-conflict message name the available quantity and the part: "Only N of '<part>' available; requested Q".
- That text is still promised by `tools/parts-stock-tool.md:85` and `pipeline/feature-2-parts-reservation/tool-design.md:50` (source "service"). The MCP stub tests also assume it (`test_server.py:227-230`).
- The controller passes `e.getMessage()` straight into `ApiError` (`PartsReservationController.java:86-89`), so the 409 body is now the single word "Conflict".
- Every backend test stayed green because none pins the stock message:
  - `PartsReservationApiTest.java:205-206` only checks that the message is not blank.
  - `PartsReservationServiceUnitTest.java:124` only checks that the message is not blank.
  - `Feature2IsolationTest.java:265-268` only checks that it does not say "not booked".
- Items affected: AC-03, DSN-03 and DSN-04, all Blocking.

**Prior Fail CMP-06: Unchanged (human decision), reclassified.**
- Nothing in `pipeline-state.json` changed. It still records approvals for requirements, architecture and verification only (`:21-22, 52-54, 121-122`). The verification approval names owner `tester-agent` (`:114`) against the old evidence.
- Under the new Tie-break 1, a missing or outdated approval is Needs Human Decision, not Fail.
  - The review stage has not completed, so no required approval entry is absent for a completed stage.
  - Nothing is provably self-recorded by an agent. The `responder` is the CLI default "human" (`:301, 310, 319`), which does not prove who typed it.
- So CMP-06 moves from Fail to Needs Human Decision. The gap itself is not closed.

**Prior Needs Human Decisions: all Unchanged (human decision).**
- AC-08: `feature-2-decisions.md:85` still lists it as open; `traceability.md` F-03 is open.
- SEC-02, SEC-05, SEC-07, CMP-01 and DSN-01: all still open in `feature-2-decisions.md:59-60, 85`. The ADR line 41 versus code order (`PartsReservationService.java:50-52`) is unchanged.

**New hygiene findings.**
- QL-04 and RM-02 (stale test counts).
  - `validation-results.md:14` and `risk-assessment-report.md` G9 say pipeline state and memory is 36.
  - `pipeline/tests/test_state.py` now has 28 test methods (25 before), plus 11 in `memory_pipeline/tests/test_memory_pipeline.py`, so 39.
  - The three new modules are not in the table at all: `test_doc_consistency.py` (17 methods), `test_review_delta.py` (6) and `test_save_review_report.py` (6).
  - `.github/workflows/c1-verify.yml:37` now runs all three.
  - The doc-consistency script only compares the table with the verbatim output in the same file, so it cannot see this.
- Advisory: `traceability.md` line numbers for the service are one line too high after line 60.
  - Examples: `requirePart` is cited at 96-99 but sits at 95-98, and `toView` is cited at 105-112 but sits at 104-111.
  - The script's 4-line window tolerates this, and its JSON is clean, so I do not count it as a Fail.

**Changed files read with no new finding.**
- `.claude/hooks/secrets_guard.py`: it never prints the matched value, and its audit file is git-ignored (`.gitignore:30`).
- `pipeline/state.py` and `state.schema.json`: `maxReviewRounds` is validated as an integer from 1 to 3 and mirrored in the schema (`state.py:95-100`, `state.schema.json:297-301`).
- `pipeline/stages.json`: the review stage has `maxReviewRounds: 2` (`:55`).
- `test_state.py`: it pins the review-stage cap of 2 (`:140-145`).
- `doc_consistency.py`, `review_delta.py`, `save_review_report.py` and their tests.
- `.claude/agents/review-agent.md`, `.github/agents/review-agent.agent.md`, `pipeline/orchestration.md` (Review section) and `c1-verify.yml`.

**Result files, verified fresh.**
- `docs/reviews/secrets-scan-result.json`: verdict `clean`, head `678f070`, `filesScanned` 180, no findings, `allowMarkers` empty.
- `docs/reviews/doc-consistency-result.json`: verdict `clean`, four checks (counts, line-refs, stage-list, acceptances), no findings.

## 1. Story verification

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| AC-01 | Pass | `PartsReservationService.java:100-102, 57-61`; `MockDataStore.java:161-167` | Re-read after the edit. Availability is derived on every read as on-hand minus ACTIVE quantity. The only write is `addReservation`, reached only after `quantity > available` is rejected. |
| AC-02 | Pass | `PartsReservationService.java:45-64` | Check order is quantity at least 1 (47), job (50-51), part (52), job SCHEDULED (53-56), stock (57-60). It creates an ACTIVE reservation linked to both with the exact quantity. |
| AC-03 | Fail | `PartsReservationService.java:58-59`; `PartsReservationController.java:86-89`; `PartsReservationApiTest.java:205-206` | The over-availability request is rejected with 409 and no state change, but the message is the generic "Conflict". It does not tell the dispatcher what is available, which this item requires. The previous round passed this with the "Only N of ... available" text. |
| AC-04 | Pass | `PartsReservationService.java:67-76` | Each reservation carries part id and name, quantity and status. Listing is allowed for any existing job, as the human approved (ADR Open question 4). |
| AC-05 | Pass | `PartsReservationService.java:82-91` | ACTIVE becomes RELEASED under the one lock. A repeat release changes nothing. Nothing is stored that could be restored twice. |
| AC-06 | Pass | `PartsReservationService.java:47-60, 69-70, 84-85`; `PartsReservationController.java:66-89` | Unknown ids give 404, a bad quantity gives 400, and every failure throws before `addReservation`. |
| AC-07 | Pass (carried forward: evidence files unchanged) | `backend/pom.xml:24-38`; `application.properties:1-8`; `Feature2IsolationTest.java:183-216`; `parts-reservation.service.ts:13-41`; `environment.ts:1-4` | Copied from the previous report. |
| AC-08 | Needs Human Decision | `traceability.md:251` (F-03) and `:274`; `feature-2-decisions.md:26-47`; spec lines 33-37 | Unchanged (human decision). The B3/B4 additions still map to no AC or plan task, and F-03 is still open. |

## 2. Quality audit

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| QL-01 | Pass | `PartsReservationService.java:21-28`; `PartsReservationController.java:33-35, 66-89` | Re-read. Constructor injection is used, the layers are intact, and every handler returns `ResponseEntity<ApiError>`. The layering smell at `dto/CreateReservationRequest.java:4-5` is carried over and is recorded rather than a break. |
| QL-02 | Pass | `RequestText.java:13`; `CreateReservationRequest.java:43`; `PartsReservationService.java:48` | Re-read. The quantity message has a single definition. Advisory carried over: the "No job with id" lookup is written twice (`PartsReservationService.java:50-51, 69-70`). |
| QL-03 | Pass (carried forward: evidence files unchanged) | `ServiceForgeApplication.java:17-29`; `application.properties:3-8`; `CorsConfigTest.java:40-82` | Copied from the previous report. |
| QL-04 | Fail (Hygiene) | `doc-consistency-result.json` (clean, so no script findings); `validation-results.md:14`; `pipeline/tests/test_state.py` (28 test methods); `risk-assessment-report.md` G9 | The script found nothing, but the documented counts predate the current sources. State and memory is 39 by method count against 36 documented, and the 29 tests in the three new modules are not in any count. Prose carried over from the previous report is also stale: `feature-2-decisions.md:80` says "pipeline and memory 36". Fix before merge. |
| QL-05 | Pass (carried forward: evidence files unchanged) | `parts-reservation.component.ts:1-92`; `parts-reservation.component.html:1-67`; `parts-reservation.service.ts:17-41` | Copied from the previous report. |
| QL-06 | Pass (covered by accepted risk) (carried forward: evidence files unchanged) | `MockDataStore.java:36, 170-176`; `risk-assessment-report.md:38` (T-8); `feature-2-decisions.md:83`; `server.py:298-324` | T-8 is "Accepted by the human on 2026-12-09" in both the register and the decisions log. The doc-consistency acceptances check is clean this round. |

## 3. Security review

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | `docs/reviews/secrets-scan-result.json:2-4, 15, 17-18`; `secrets_guard.py:21, 55-62` | Verdict is `clean`, head `678f070` equals the commit named, and `filesScanned` is 180. `allowMarkers` is empty, so there is nothing to justify. The text "secrets-scan: allow" appears only in `secrets_scan.py`, its test and `ai-use-log.md`, which is consistent with the empty list. Limits: I cannot recompute the content hash, and the scanner has no entropy rule. |
| SEC-02 | Needs Human Decision | `PartsReservationController.java:47-64`; `risk-assessment-report.md:55` (C-3); `feature-2-decisions.md:85` | Unchanged (human decision). There is still no authentication, and C-3 has no "Accepted by the human" line. |
| SEC-03 | Pass (carried forward: evidence files unchanged) | `CreateReservationRequest.java:38-60`; `PartsReservationController.java:71-74`; `server.py:218-233, 496-502`; `critic.py:146-148` | Copied from the previous report. |
| SEC-04 | Pass (carried forward: evidence files unchanged) | `RequestText.java:10-32`; `PartsReservationController.java:71-74, 81-84`; `ErrorEchoCapTest.java:37-67` | Copied from the previous report. The framework-default body for 405 and 415 remains an unverified residual. |
| SEC-05 | Needs Human Decision | `server.py:240-250, 282-286`; `PartsReservationService.java:54-55, 59`; `feature-2-decisions.md:85` | Unchanged (human decision). The service messages I re-read contain only ids, status and quantities, with no personal data. The open point is still technician names in the dispatch brief. |
| SEC-06 | Pass (carried forward: evidence files unchanged) | `ServiceForgeApplication.java:17-29`; `application.properties:8`; `CorsConfigTest.java:46-77` | Copied from the previous report. |
| SEC-07 | Needs Human Decision | `server.py:417-518`; `critic.py:140-190`; `risk-assessment-report.md:32, 45, 57` | Unchanged (human decision). T-2 and B-2 still have no explicit human acceptance. |
| SEC-08 | Pass (carried forward: evidence files unchanged) | `server.py:349-518`; `README.md:11-20` | Copied from the previous report. |
| SEC-09 | Pass (carried forward: evidence files unchanged) | `sanitize.py:13-25`; `server.py:182-206, 412, 454-465, 529-539`; `test_guardrail.py:333-376` | Copied from the previous report. The catalog `id` and `onHand` advisory carries over. |
| SEC-10 | Pass | `PartsReservationService.java:45-64, 83-90`; `MockDataStore.java:125-132, 178-182`; `PartsReservationConcurrencyTest.java:60-141` | Re-read. The stock check and `addReservation` still sit in one `withPartsLock` section. The MCP per-job lock evidence is unchanged and carried over (`server.py:417-465, 516-518`). |
| SEC-11 | Pass (covered by accepted risk) | `c1-verify.yml:12, 14, 15, 25, 27, 28, 32`; `risk-assessment-report.md:58` (C-5); `feature-2-decisions.md:83` | The workflow changed, but only by adding steps that run local scripts (`:37-41`). No new action or dependency was added. The floating `@v4` and `@v5` tags and `ubuntu-latest` are covered by C-5, "Accepted by the human on 2026-12-09" for the mock target. The acceptances check is clean. Direct dependencies are pinned (`mcp==2.3.0`, `tiktoken==0.9.0`). Not production-ready. |

## 4. Compliance

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| CMP-01 | Needs Human Decision | `PartsReservationService.java` (no buffer reference, re-read); `TechnicianAvailabilityService.java:75-100`; `server.py:353, 387`; `feature-2-decisions.md:85` | Unchanged (human decision). The reservation service has no reference to the buffer. The open question is whether the B3 read-only availability adapter counts under the rule. |
| CMP-02 | Pass (carried forward: evidence files unchanged) | `critic.py:15, 140-190`; `server.py:209-215, 417-518`; `test_critic.py:96-113`; `test_guardrail.py:62-114, 216-263, 273-306` | Copied from the previous report. |
| CMP-03 | Pass (not applicable) (carried forward: evidence files unchanged) | no `memory_pipeline/` file in the change list; `server.py` has no memory reference | The change list contains `state.py` and `state.schema.json`, which are run-state files and not memory code. |
| CMP-04 | Pass (carried forward: evidence files unchanged) | `PartsReservationController.java:28-35`; `MockDataStore.java:40-64`; `pom.xml:24-38`; `ContractShapeTest` | Copied from the previous report. |
| CMP-05 | Pass | `feature-2-decisions.md:7-87`; `PartsReservationService.java:50-56, 82-91, 100-102`; `stages.json:42-60` | Re-traced. Derived availability, the five defaults, the one lock, the `qa-agent` owner and the review stage with its 2-round cap (`stages.json:55`, `test_state.py:140-145`) are all in code or registry. Note: the entry at `feature-2-decisions.md:82` ("a contradictory tool contract was corrected") is undone in behaviour by the new message at `PartsReservationService.java:59`. I record that under DSN-04, not here. |
| CMP-06 | Needs Human Decision | `pipeline-state.json:21-22, 52-54, 113-122, 301-319`; `stages.json:22-60`; `review-checklist-rule.md:26` (Tie-break 1) | Prior Fail, reclassified by the new tie-break. The verification approval is outdated: it is for tester-agent-era evidence. There is no `planning` or `review` stage in the run state, and the B3/B4 design approvals and the risk acceptances exist only as prose. None of this is provably self-recorded, and the review stage has not completed. Decision: reopen verification on the current qa-agent evidence and record the approval through the state CLI, and add the planning and review stages to the run. |

## 5. Design alignment

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| DSN-01 | Needs Human Decision | `architecture-adr.md:41-42` against `PartsReservationService.java:50-52`; `traceability.md:249` (F-01) | Unchanged (human decision). The ADR says part then job, and the code checks the job first. The ADR's 409 for "quantity exceeds availability" (`:120`) is still met by status code. |
| DSN-02 | Pass | `doc-consistency-result.json` (clean); `implementation-plan.md:3-8`; `traceability.md:48-60` | The script reports no findings. All service elements are present in the traceability table. Advisory: the line numbers after line 60 are now off by one (see Delta). `plan-check.md` still does not exist. |
| DSN-03 | Fail | `tool-design.md:50`; `PartsReservationService.java:59` | The documented 409 output shape for the reserve call ("Only 1 of '...' available; requested 2", source "service") is not produced by the code. This is the same root cause as AC-03 and DSN-04. The rest of the DSN-03 evidence (budget, lockout, fail-closed, 8 s deadline, no release tool, `server.py`, `critic.py`, `client.py`, `sanitize.py`) is unchanged and was not re-opened. |
| DSN-04 | Fail | `tools/parts-stock-tool.md:85`; `PartsReservationService.java:59`; `PartsReservationController.java:86-89` | The REST contract documents the 409 message text, and the live response is now just "Conflict". The "not booked" text still matches (`PartsReservationService.java:54-55`). It is a contract difference that no test catches. The Python client output also depends on this message (`parts-stock-tool.md:85`, `reserve_part_for_job failed (HTTP 409): ...`). |
| DSN-05 | Pass | `stages.json:5-60`; `pipeline-coordinator.md:4`; `.claude/agents/` and `.github/agents/` listings | Re-checked after the registry change. Owners and participants are ba-agent, architect-agent, design-review-agent, developer-agent, qa-agent and review-agent. All are in the `Agent(...)` list, and all have `.claude/agents` files and Copilot twins. `tester-agent` is no longer an owner. The AGENTS.md stage list matches `stages.json` (stage-list check clean). |
| RM-01 | Pass (carried forward: evidence files unchanged) | `risk-assessment-report.md:31-58, 71-80`; `critic.py`, `server.py`, `client.py`; `test_critic.py:8-85`; `test_guardrail.py:117-197`; `CorsConfigTest.java:79-82` | Copied from the previous report. The mutation-check claim G1 still cannot be run by me. |
| RM-02 | Fail (Hygiene) | `doc-consistency-result.json` (clean); `validation-results.md:14, 54-57`; `risk-assessment-report.md` G9; method counts in `pipeline/tests/` | Same cause as QL-04. The report's state and memory number (36) no longer equals the current number (39). The 29 tests in the new modules have no recorded result. The validation file's suites were captured on 2026-12-09, before the service edit, so the claim that 115 backend tests pass is not shown for the current `PartsReservationService.java`. G10 is still shown as pending. Fix before merge. |
| RM-03 | Pass (carried forward: evidence files unchanged) | `risk-assessment-report.md:86-97` | Copied from the previous report. No production blocker is claimed closed, and the verdict scope (mock GO, production NO-GO) matches this target. The report's own condition, that G10 passes, is still unmet. |

## Needs human decision

1. **AC-08 scope.** Does the B3/B4 work belong to Feature 2? Options: amend the spec and plan; record B3/B4 as the authority; or split it out.
2. **SEC-02 authentication.** Options: record C-3 as accepted for mock, as T-8, T-9 and C-5 were; or add authentication.
3. **SEC-05 technician names in the dispatch brief.** Options: record names as a design requirement of the brief; or emit ids only.
4. **SEC-07 residuals T-2 and B-2.** Options: record both as accepted for mock; add a host permission prompt for `reserve_part_for_job`; or require notes server-side.
5. **CMP-01 read-only availability adapter.** Options: record it as outside the 45-minute rule, with B3 s.9 as the authority; or move it out of Feature 2.
6. **CMP-06 verification and design approvals.** Options: the human reopens verification on the current qa-agent evidence, then approves and records the B3/B4 design approvals and the three risk acceptances through the state CLI; or states in the decisions log that the earlier approvals stand.
7. **DSN-01 check order (F-01).** Options: amend ADR line 41 to "job, then part" (human-approved edit); or reorder the code.

## Failures

**AC-03 (Blocking), DSN-04 (Blocking) and DSN-03 (Blocking): the stock-conflict message names nothing.**
- Code path: `POST /api/jobs/{jobId}/reservations` with a quantity over availability. `PartsReservationService.reserve` throws at line 59, and `PartsReservationController.handleConflict` returns it as the body.
- Smallest change: at `PartsReservationService.java:59`, restore the specific message. For example, `"Only " + available + " of '" + part.getName() + "' available; requested " + quantity`, matching `tools/parts-stock-tool.md:85`.
- Also add an assertion that the 409 body contains the available count. Do this in `PartsReservationApiTest.ac3_overByOneIsConflictAndChangesNothing` and the unit test at `PartsReservationServiceUnitTest.java:122-124`. Without it, this regression repeats silently.
- Then re-run verification, since the recorded backend run predates this edit.

**QL-04 and RM-02 (Hygiene, fix before merge): stale test counts.**
- Code path: not code. It is the documented numbers in `validation-results.md`, `risk-assessment-report.md` G9 and `feature-2-decisions.md:80`.
- Smallest change: re-run the pipeline state and memory suites and the three new modules. Record 39 (or the real run output) and the new module counts with verbatim output. Update the G9 row and the decisions line. Optionally have `doc_consistency.py` count test methods in the sources, so this check cannot miss it again.

## Totals

- Pass: 27 (6 in story verification, 5 in quality, 8 in security, 4 in compliance, 4 in design alignment). This includes QL-06 and SEC-11 (accepted risk) and CMP-03 (not applicable).
- Fail: 5 (3 Blocking: AC-03, DSN-03, DSN-04; 2 Hygiene: QL-04, RM-02).
- Needs Human Decision: 7 (AC-08, SEC-02, SEC-05, SEC-07, CMP-01, CMP-06, DSN-01).
- Items: 39 of 39.

## Recommendation

**No-Ship.**
- AC-03, DSN-03 and DSN-04 are Blocking Fails with a single code cause: the stock-conflict message at `PartsReservationService.java:59` was reduced to "Conflict", and no test, document check or scan caught it.
- This is a code defect, not a documentation or gate item, so the convergence stop does not apply. One small fix plus an asserting test closes it.
- Fix before merge (Hygiene, not blocking by themselves): QL-04 and RM-02 (stale test counts).
- Seven items are Needs Human Decision. CMP-06 is now correctly in that group under the new tie-break, and it is the only one of them that was a Fail before.
- Not production-ready. The open production blockers listed in `risk-assessment-report.md` section 6 are unchanged: no authentication or audit log, the T-2 notes-omission bypass, direct REST writes that skip the critic, floating CI versions and old frameworks, and an unbounded reservation list.
- G10, the live smoke against the real backend, is still pending. It would have caught this regression, and the report's own condition for a mock GO is unmet.

Recommendation only: a human owns the ship decision.

STATUS: DONE

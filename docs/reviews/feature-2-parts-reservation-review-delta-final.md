> **Delta re-review (round 1 of 2) after the fixes** to the Hygiene items, AC-03 test assertions, the SEC-05 acceptance (C-6) and the review stage start. Given the final report, the change list from review_delta.py and the fix evidence. Result: 0 Blocking Fails, 1 Hygiene Fail (stale open-item wording, fixed afterwards), 1 Needs Human Decision (CMP-06). It took 153 s, 116k tokens and 22 tool calls against 734 s, 290k and 113 for the independent review. Saved verbatim by `pipeline/shared/save_review_report.py` from agent a30a42c482dc1232a (report SHA-256 add6c2014b6f0ea3); nothing below the line was edited.

---

# Review: feature-2-parts-reservation (re-review, delta round 1 of 2)

- Commit: bb03ad8. The working tree holds uncommitted changes, and the secrets scan covered the working tree.
- Target environment: mock/training. **The code is not production-ready**: risk report section 6 lists blockers 1 to 7, all open (`pipeline/feature-2-parts-reservation/risk-assessment-report.md:89-97`).
- Date: 2026-12-10.
- Previous report: `docs/reviews/feature-2-parts-reservation-review.md`. I read it first, as the re-review mode requires. I opened no other file under `docs/reviews/` except the three result files.
- Checklist and severity rules: `.claude/rules/review-checklist-rule.md`, read first.
- Change list: 3 Java test files, `feature-2-decisions.md`, `pipeline-state.json`, `risk-assessment-report.md`, `test-plan.md` and `traceability.md`. I read all of them in full. Nothing was added or removed.
- Result files, verified fresh and not re-run:
  - Secrets scan: `verdict` clean, `head` bb03ad8, `filesScanned` 186 (was 184), `findings` empty, `allowMarkers` empty (`docs/reviews/secrets-scan-result.json:2,4,15,17,18`). I cannot recompute `contentSha256` (no shell), so I cannot prove the scan ran after the last edit. The file count rising from 184 to 186 is consistent with a re-scan.
  - Doc consistency: `verdict` clean, checks counts, line-refs, stage-list, acceptances and source-counts, `findings` empty (`docs/reviews/doc-consistency-result.json:2-10`).
  - G10 live smoke: `verdict` pass, `head` bb03ad8, 9 checks all `passed:true` (`docs/reviews/g10-live-smoke-result.json:2-3`). The checks are S0, S0b, S1, S1b, S2, S3a, S3b, S4 and S5.
  - Test counts. The changed Java tests keep their method counts: `PartsReservationServiceUnitTest` 11, `Feature2IsolationTest` 13. `TechnicianAvailabilityServiceTest` is 18 and `ContractShapeTest` is 8. All of these equal `test-plan.md:34,69`. The fixes changed assertions only, not test counts, and the doc-consistency `source-counts` check is clean.

## Prior Fail and Needs Human Decision items

| Item | Previous verdict | Now | Evidence |
|---|---|---|---|
| QL-04 | Fail (Hygiene) | **Still failing (Hygiene)**. The four cited statements are fixed, but the same kind of stale "open item" remains elsewhere. | See the QL-04 row. |
| DSN-02 | Fail (Hygiene) | **Resolved** | `traceability.md:221` |
| SEC-05 | Needs Human Decision | **Resolved** (now Pass, accepted risk) | `risk-assessment-report.md:59`; `feature-2-decisions.md:100-101` |
| CMP-06 | Needs Human Decision | **Unchanged (human decision)** | `pipeline-state.json:22,54,156,183-214` |

## 1. Story verification

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| AC-01 | Pass (carried forward: evidence files unchanged) | `PartsReservationService.java:101-103`; `MockDataStore.java:161-167`; `Part.java:9-16`; `PartsReservationService.java:57-61` | Carried. |
| AC-02 | Pass (carried forward: evidence files unchanged) | `PartsReservationService.java:45-65`; `PartsReservationController.java:47-54`; `CreateReservationRequest.java:38-60` | Carried. |
| AC-03 | Pass | `PartsReservationService.java:59-60`; `PartsReservationApiTest.java:203-208`; `PartsReservationServiceUnitTest.java:122-125`; `MockDataStore.java:45`; `g10-live-smoke-result.json:28` | The prior test-weakness advice is now done. The code builds "Only N of '<part>' available; requested M", and `addReservation` still comes after the check. Both Java tests now assert the exact text. The API test expects "Only 5 of 'Digital thermostat' available; requested 6", and the unit test expects "...3...requested 4". Both equal what the service builds for seeded part 3 (on hand 5). Both also assert that state is unchanged. A generic or "Conflict" message would now fail both tests. I take the Coordinator's mutation check as a claim, because I cannot re-run it. I did re-derive the expected strings from the code. |
| AC-04 | Pass | `PartsReservationService.java:68-77`; `ReservationView.java:8-9`; `feature-2-decisions.md:21-22` | The decisions file changed, so I re-read it. Lines 21-22 still record the deliberate default: list and release for any existing job, and cancelling does not release. The code is unchanged. |
| AC-05 | Pass (carried forward: evidence files unchanged) | `PartsReservationService.java:83-92` | Carried. |
| AC-06 | Pass (carried forward: evidence files unchanged) | `PartsReservationController.java:66-89`; `CreateReservationRequest.java:38-60`; `PartsReservationService.java:47-56` | Carried. |
| AC-07 | Pass (carried forward: evidence files unchanged) | `backend/pom.xml:24-37`; `application.properties:1-8`; `parts-reservation.service.ts:13-41`; `environment.ts:3` | Carried. |
| AC-08 | Pass | `feature-2-parts-reservation.md:8,33-37`; `architecture-adr.md:254-260`; `traceability.md:263-290`; `traceability.md:221` | `traceability.md` changed, so I re-checked it. Mapping still holds, and the section 'Resolution of open flags' still closes F-01 to F-03. `live_smoke.py` now has a trace row. It is evidence tooling for G10, not product behaviour. Nothing from "Out of scope" has appeared. |

## 2. Quality audit

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| QL-01 | Pass (carried forward: evidence files unchanged) | `PartsReservationController.java:28-35,37-64`; `PartsReservationService.java:21-28`; `MockDataStore.java:27-28`; `build-code-skill/SKILL.md:10-27` | Carried. |
| QL-02 | Pass (carried forward: evidence files unchanged) | `RequestText.java:13`; `CreateReservationRequest.java:42-43`; `PartsReservationService.java:47-48`; `QuantityRuleSingleSourceTest.java:30-39`; `parts-reservation.service.ts:21-29` | Carried. The residual from the first report (the `< 1` literal in both the DTO and the service) is unchanged. |
| QL-03 | Pass (carried forward: evidence files unchanged) | `ServiceForgeApplication.java:17-29`; `application.properties:3-8`; `server.py:339`; `test_guardrail.py:175-197` | Carried. |
| QL-04 | **Fail (Hygiene)** | `doc-consistency-result.json:10` (script clean); fixed: `feature-2-decisions.md:73,78`, `test-plan.md:29`, `Feature2IsolationTest.java:275`; still stale: `feature-2-decisions.md:59-60`, `:67`; `traceability.md:250` | The four prior items are **fixed**. `:73` now says the run state was archived and re-created (and `pipeline-state.json` shows qa-agent and `planning`). `:78` says the re-created run state contains the stage with its Ship approval pending. `test-plan.md:29` says the difference is "recorded in ADR Addendum A1". The test comment at `Feature2IsolationTest.java:275` cites ADR Addendum A1. **New stale statements of the same kind, which the first report missed:** (1) `feature-2-decisions.md:59-60` still says "Open item for the human: ADR line 41 ... neither was edited", although Addendum A1 and `:98` closed it. (2) `:67` still lists "Open items for the human: the ADR-versus-code check-order item", although `:85` says all open decisions are resolved. (3) `traceability.md:250` (flag F-01) says "Already recorded as open in the decisions log (l.59-60)". The F-01 row is historical and the closing 'Resolution of open flags' table is correct, so this one is minor. None of these misdescribes security or contract behaviour, so it stays Hygiene. |
| QL-05 | Pass (carried forward: evidence files unchanged) | `parts-reservation.component.ts:23-91`; `parts-reservation.service.ts:17-41` | Carried. |
| QL-06 | Pass (accepted risk) | `risk-assessment-report.md:38` (T-8); `feature-2-decisions.md:83`; `server.py:298-324`; `test_guardrail.py:163-198` | Both changed documents re-read. T-8 still reads "Accepted by the human on 2026-12-09 for the mock/training environment" in the register and in the decisions log, and names QL-06. |

## 3. Security review

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | `secrets-scan-result.json:2,4,15,17,18` | `verdict` is clean, `head` is bb03ad8, `filesScanned` is 186, and `allowMarkers` is empty, so there is no allow-marker reason to check. The caveat above applies: I cannot prove the scan came after the last edit. |
| SEC-02 | Pass (accepted risk) | `risk-assessment-report.md:55` (C-3); `feature-2-decisions.md:101`; `application.properties:3-4`; `CorsConfigTest.java:79-82` | C-3 is unchanged and recorded in both places. The provenance caveat under CMP-06 applies. |
| SEC-03 | Pass (carried forward: evidence files unchanged) | `CreateReservationRequest.java:38-60`; `PartsReservationController.java:71-74`; `server.py:218-233`; `critic.py:145-148` | Carried. |
| SEC-04 | Pass (carried forward: evidence files unchanged) | `RequestText.java:10,22-32`; `PartsReservationController.java:73,83`; `ErrorEchoCapTest.java:37-67` | Carried. |
| SEC-05 | **Pass (accepted risk)** | `risk-assessment-report.md:59` (C-6); `feature-2-decisions.md:100-101`; `tool-design.md:126-131`; `security-design.md:91`; `server.py:248-250` | **Fixed.** C-6 is in the register and names SEC-05. It carries "Accepted by the human on 2026-12-10 for the mock/training environment" and its scope includes this target. The decisions log has the same acceptance at `:100-101`, so both places carry it (tie-break 2). The residual of 4 (low) is stated. Provenance: this acceptance shares the blanket-sentence provenance described under CMP-06. I applied tie-break 2 on the same basis as the other 2026-12-10 acceptances (C-3, T-2, B-2). |
| SEC-06 | Pass (carried forward: evidence files unchanged) | `ServiceForgeApplication.java:17-29`; `application.properties:8`; `CorsConfigTest.java:46-77`; `PartsReservationController.java:47-64` | Carried. |
| SEC-07 | Pass (accepted risk) | `server.py:478-518,417-465`; `critic.py:140-184`; `risk-assessment-report.md:32,45,57`; `feature-2-decisions.md:83,101` | Re-read the changed documents. T-9 (2026-12-09), T-2 and B-2 (2026-12-10) are each accepted in both the register and the decisions log. All three remain production blockers (`:91,93,96`). |
| SEC-08 | Pass (carried forward: evidence files unchanged) | `server.py:349-415,467-518`; `g10-live-smoke-result.json:7-11` | Carried. The G10 result was verified fresh above: S0 shows two read tools, one write tool and no release tool. |
| SEC-09 | Pass (carried forward: evidence files unchanged) | `sanitize.py:13-21`; `server.py:165-215,412-413,458-459,535-536`; `critic.py:20-31` | Carried. The earlier observation stands: the catalog resource passes `id` and `onHand` through unchecked. |
| SEC-10 | Pass (carried forward: evidence files unchanged) | `MockDataStore.java:125-132,178-182`; `PartsReservationService.java:45-65`; `server.py:420-452,516-518`; `test_guardrail.py:117-160` | Carried. |
| SEC-11 | Pass (accepted risk) | `c1-verify.yml:14,16,28`; `pyproject.toml:6,9`; `pom.xml:7-12`; `package.json:10-26`; `risk-assessment-report.md:58`; `feature-2-decisions.md:83` | C-5 is unchanged and recorded in both places. Note from the first report: Python transitive dependencies have no lock file, and C-5 does not name them. |

## 4. Compliance

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| CMP-01 | Pass | `TechnicianAvailabilityService.java:31,70-100`; `server.py:385-388`; `Feature2IsolationTest.java:120-179`; `feature-2-decisions.md:99`; `architecture-adr.md:259` | `Feature2IsolationTest.java` is in the change list, so I re-read it in full. Lines 120-179 are intact. The source scan forbids `TRAVEL_BUFFER`, `TechnicianAvailabilityService` and `bufferMinutes` in the 11 Feature 2 sources, and the before-and-after availability checks are unchanged. The only edit in the file is the comment at `:275`. The decisions entry at `:99` is unchanged. |
| CMP-02 | Pass (carried forward: evidence files unchanged) | `critic.py:15,140-161`; `server.py:480-518,417-465`; `test_guardrail.py:62-114,200-297` | Carried. |
| CMP-03 | Pass (carried forward: evidence files unchanged) | `git status` snapshot; no `memory_pipeline/` file modified | Not applicable. The git status snapshot at the start of this task still shows no memory code changed. |
| CMP-04 | Pass (carried forward: evidence files unchanged) | `pom.xml:24-37`; `MockDataStore.java:40-64`; `PartsReservationController.java:66-89` | Carried. |
| CMP-05 | Pass | `feature-2-decisions.md:7-105` against the code | The decisions file changed, so I re-read every entry. The entries stay traced to code as in the first report. The C-6 acceptance (`:100-101`) is reflected in the register and the SEC-05 behaviour (`server.py:248-250`). Entries are marked superseded where needed: `:64-66,80,85`. |
| CMP-06 | **Needs Human Decision** | `pipeline-state.json:22,54,156` (approvals); `:183-214` (review stage); `:377-390` (events); `feature-2-decisions.md:96,102` | **Unchanged (human decision).** The state now matches the fix evidence. The `review` stage is `in_progress`, attempt 1 started, `reviewRound` is 1 (`:191,204-211`), and the `review_round_recorded` event exists (`:384-389`). Its approval stays `pending` with no evidence (`:192-194`). That is correct: the review stage's Ship approval is for the human. The three gate approvals are exactly as before. They are labelled "human" but rest on one blanket sentence applied by the Coordinator in a batch. All three were recorded within three seconds, and the records say plainly that they are a backfill. I agree with the Coordinator's instruction not to treat this round as a confirmation. This is not a Fail, because no required approval is missing and none is self-recorded by an agent. Tie-break 1 applies. |

## 5. Design alignment

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| DSN-01 | Pass (carried forward: evidence files unchanged) | `architecture-adr.md:38-48,87-121,254-260`; `PartsReservationService.java:45-65`; `PartsReservationController.java:47-89` | Carried. |
| DSN-02 | **Pass** | `traceability.md:221`; `live_smoke.py:35,40,44,78,83,134`; `security-design.md:157` (7.1); `risk-assessment-report.md:81` (G10) | **Fixed.** The new row names `Session`, `backend`, `active_units`, `record`, `main_async` and `main`. These match the `def` and `class` lines in `live_smoke.py`. It traces them to G10 and to `security-design.md` section 7.1, which exists at `:157`. Plan tasks T-01 to T-06 are unchanged and delivered. The doc-consistency script is clean. Observation, not a Fail: the row sits under the heading "8.4 sanitize.py and models.py" and the section 8 path prefix, although the script lives in the outer tool directory. The row gives the full path. `Session.call` and `Session.tools` are not named individually, but the row traces the whole script to G10. |
| DSN-03 | Pass (carried forward: evidence files unchanged) | `security-design.md:37-40,103-115,130-134,148-153`; `tool-design.md:104-117,130-141,162-165`; `server.py:240-295,483-516`; `critic.py:15-32` | Carried. |
| DSN-04 | Pass (carried forward: evidence files unchanged) | `PartView.java:4`; `ReservationView.java:8-9`; `TechnicianAvailabilityView.java:4-5`; `models.py:8-32`; `parts-stock-tool.md:36-69,107-112`; `g10-live-smoke-result.json:13-17` | Carried. The G10 result was verified fresh above. |
| DSN-05 | Pass (carried forward: evidence files unchanged) | `stages.json:6,14-15,24-25,35,44,53`; `pipeline-coordinator.md:4`; `.claude/agents/` listing | Carried. |
| RM-01 | Pass | `risk-assessment-report.md:31-59`; `critic.py:163-184`; `test_critic.py:8-85`; `server.py:298-324,420`; `application.properties:4`; `CorsConfigTest.java:79-82` | The report changed, so I re-checked it. The new C-6 names mitigations that exist: names sanitised and capped at 80 (`sanitize.py:13-21`, carried), customer names not emitted, nothing logged. Earlier spot-checks hold: T-1 corpora, T-3 and T-4, T-7 and T-8 (`JobLocks`), B-1, and C-3 (loopback binding, tested). Items marked "not built" (C-2 audit log, token ceilings) are stated as unbuilt. |
| RM-02 | Pass | `risk-assessment-report.md:80-81`; `validation-results.md:12-16,27-40,92`; `g10-live-smoke-result.json:2-3` | G9 still gives backend 115, MCP 98, pipeline and memory 39, registry and secrets 16, review tooling 34. `validation-results.md` is not in the change list, and the doc-consistency `counts` and `source-counts` checks are clean. G10 "9 of 9" equals the result file. No pending gate is shown as passed. The report states nothing about review approval being granted. |
| RM-03 | Pass | `risk-assessment-report.md:85-99` | The verdict is "GO for the mock/training environment; NO-GO for production", matching this review's target. Blockers 1 to 7 are listed as open, and C-6 does not claim any as closed. |

## Needs human decision

1. **CMP-06: do the three recorded gate approvals stand? (Unchanged; nothing in this round resolves it.)** `pipeline-state.json:22,54,156` records approvals for requirements, architecture-review and verification. They rest on one sentence that names no stage. The Coordinator applied it in one backfill batch, with the CLI default responder "human". The requirements record says "Spec and criteria stand as written", but the spec's In scope text and artifacts block were amended on the same day. The verification record is a fresh approval of evidence the human has not seen stage by stage.
   - Options:
     - (a) The human states in the session that the sentence covers these three gates and the amended spec, and the Coordinator records that through the state CLI.
     - (b) The human re-approves each gate separately.
     - (c) The human rejects the backfill, and the stages are reopened and re-approved before ship.
   - Scope of the same provenance: the 2026-12-10 acceptances (C-3, T-2, B-2, **C-6**) and the AC-08, CMP-01, DSN-01 and SEC-05 decisions. I treated each as valid under tie-break 2 because each carries "Accepted by the human on 2026-12-10" in both places. One written ratification would close all of them.
   - Also open by design: the human's own Ship approval on the `review` stage stays pending (`pipeline-state.json:192-194`).

## Delta since previous report

**Fixed (3):**
- DSN-02: `traceability.md:221` is a new row for `live_smoke.py`. Its element names match the script, and its trace targets exist.
- SEC-05: C-6 is in the risk register (`risk-assessment-report.md:59`) and in the decisions log (`feature-2-decisions.md:100-101`). It is now Pass (accepted risk).
- AC-03 advice: both Java tests assert the exact message. I verified the expected strings against `PartsReservationService.java:59-60` and the seed data.

**Partly fixed, still failing (1):**
- QL-04 (Hygiene). The four prior statements are corrected, and I verified each:
  - `feature-2-decisions.md:73`
  - `feature-2-decisions.md:78`
  - `test-plan.md:29`
  - `Feature2IsolationTest.java:275`

  Stale "open item" statements about the closed check-order question remain. They are at `feature-2-decisions.md:59-60` and `:67`, and in a historical cross-reference at `traceability.md:250`.

**Unchanged (human decision) (1):** CMP-06. The review stage is now started and round 1 is recorded (`pipeline-state.json:191-211`). The three gate approvals are exactly as before.

**New findings:** only the extension of QL-04 above. It is the same class of defect, found in prose the first report did not list. I found no other drift in the changed files. Nothing in the changed test files weakens an assertion.

**Regressions:** none.
- The risk report's section 5 and 6 line numbers moved by one after C-6 was inserted. I re-cited the new lines (`:80-81`, `:85-99`, `:89-97`).
- The G10 gate result and test counts are verified fresh and unchanged.

**Convergence:** the one remaining Fail is a Hygiene documentation item, and the one remaining Needs Human Decision needs the human. Another round would not close the Needs Human Decision. The Hygiene fix is mechanical and needs no review round.

## Failures

Hygiene only. This item does not by itself make the report No-Ship.

- **QL-04** catches stale statements about a closed question.
  - **Path:** `pipeline/decisions/feature-2-decisions.md:59-60` and `:67` still present the ADR-versus-code check-order question as an open item for the human, and `traceability.md:250` points to it as "open in the decisions log".
  - **Smallest change that resolves it:**
    - In `:59-60`, append "Resolved 2026-12-10: ADR Addendum A1 (job, then part); see the entry of that date".
    - In `:67`, drop the check-order item from "Open items for the human" or mark it resolved.
    - In `traceability.md:250`, change "recorded as open" to "was recorded as open; resolved by A1".

## Totals

- Pass: 37. This includes accepted-risk Passes for QL-06, SEC-02, SEC-05, SEC-07 and SEC-11, and one not-applicable Pass for CMP-03. AC-08 and CMP-01 are Pass by recorded human decision. In this table the 37 are: 5 Pass (accepted risk) + CMP-03 + 31 other Pass. Of the 37 Pass verdicts, 23 are carried forward and 14 are re-checked fresh: AC-03, AC-04, AC-08, SEC-01, CMP-01, CMP-05, DSN-02, RM-01, RM-02 and RM-03, plus the five accepted-risk items (QL-06, SEC-02, SEC-05, SEC-07, SEC-11). The two accepted-risk items counted twice here (SEC-02 and QL-06) are included once in the 37.
- Fail: 1 (Hygiene: QL-04).
- Needs Human Decision: 1 (CMP-06).
- Total items: 39 (37 + 1 + 1).
- Blocking Fails: 0.
- Previous round: 35 Pass, 2 Fail (both Hygiene), 2 Needs Human Decision.

## Recommendation

**Ship for the mock/training environment: recommended, conditional on the human resolving CMP-06.** The Hygiene item is listed under "Fix before merge".

- **Why.** There are zero Blocking Fails.
  - AC-03 is now pinned by exact-message Java assertions.
  - SEC-05 is a Pass (accepted risk), because the acceptance now sits in both the register and the decisions log.
  - DSN-02 is a Pass.
  - SEC-01 is clean at bb03ad8, and the doc-consistency and G10 results are clean and pass.
  - Every other item is a Pass or carried forward.
- **Fix before merge (Hygiene).** QL-04: the three stale "open item" statements above.
- **Needs a human.**
  - CMP-06: confirm the scope of the blanket approval or re-approve each gate.
  - The `review` stage's own Ship approval is still pending, by design.
- **Not production-ready.** Production blockers 1 to 7 stay open (`risk-assessment-report.md:89-97`). Accepted risks T-2, T-8, T-9, B-2, C-3, C-5 and the new C-6 must be revisited before any production use.
- **Other observations (not checklist failures).**
  - `plan-check.md` was never produced for the planning stage.
  - The catalog resource still passes `id` and `onHand` through unchecked.
  - The Python transitive dependencies have no lock file.

Recommendation only: a human owns the ship decision.

STATUS: DONE

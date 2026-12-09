> **Final confirming review (independent)** of the unplanted code after the run 1 to 5 fixes, the human decisions of 2026-12-10, the re-created run state and the live smoke. Result: Ship recommended for the mock/training environment, 0 Blocking Fails, 2 Hygiene Fails, 2 Needs Human Decision. The run 5 report is kept as -run5.md. Saved verbatim by `pipeline/shared/save_review_report.py` from agent a468dd87bb8a7588a (report SHA-256 9c360c287893237d); the report below the line is unedited, and the Coordinator note at the end was added afterwards.

---

# Review: feature-2-parts-reservation

- Commit: bb03ad8 (working tree holds uncommitted changes: docs, rule file, run state, results. `git status` shows no modified backend or MCP source file, so the code read is the committed code.)
- Target environment: mock/training. **The code is not production-ready** (risk report section 6, blockers 1 to 7, `risk-assessment-report.md:88-96`).
- Date: 2026-12-10. Final confirming review, fully independent. I opened no earlier report under `docs/reviews/`; I read only `secrets-scan-result.json`, `doc-consistency-result.json` and `g10-live-smoke-result.json`.
- Checklist read first: `.claude/rules/review-checklist-rule.md`.
- Result files verified, not re-run:
  - Secrets scan: `verdict` clean, `head` bb03ad8, `filesScanned` 184, `allowMarkers` empty (`docs/reviews/secrets-scan-result.json:2,4,15,18`).
  - Doc consistency: `verdict` clean, `findings` empty (`docs/reviews/doc-consistency-result.json:2,10`).
  - G10 live smoke: `verdict` pass, `head` bb03ad8, 9 of 9 checks (`docs/reviews/g10-live-smoke-result.json:2,3`).
- Test counts re-derived from the sources:
  - Backend: 106 `@Test`/`@ParameterizedTest` methods. `TechnicianAndJobControllerTest` expands to 22 cases (11 plain, 7 CSV rows, 4 value rows), so 106 - 13 + 22 = 115. This equals the 115 in `validation-results.md:12` and `:27-40`. The per-class sum is also 115.
  - MCP: 98 `def test_`.
  - Pipeline and memory: 28 + 11 = 39.
  - Registry and secrets: 6 + 10 = 16.
  - Review tooling: 6 + 6 + 22 = 34.
  - These match `validation-results.md:12-16` and `risk-assessment-report.md:79`.

## 1. Story verification

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| AC-01 | Pass | `PartsReservationService.java:101-103`; `MockDataStore.java:161-167`; `Part.java:9-16`; `PartsReservationService.java:57-61` | Available is derived on every read (on-hand minus the sum of ACTIVE quantities). `Part.onHandQuantity` is final, so there is no stored counter to drift. `addReservation` is reached only after `quantity > available` is rejected, under the one lock, so it cannot go negative. I found no second write path: `addReservation` and `setStatus` each have exactly one caller, in the service. |
| AC-02 | Pass | `PartsReservationService.java:45-65`; `PartsReservationController.java:47-54`; `CreateReservationRequest.java:38-60` | Preconditions run in this order: positive integer-token quantity (400), job exists (404), part exists (404), job SCHEDULED (409, "booked" per ADR A1), then stock. It creates an ACTIVE reservation with jobId and partId, returns 201, and availability drops by exactly the quantity. |
| AC-03 | Pass | `PartsReservationService.java:58-62`; `PartsReservationApiTest.java:200-215`; `g10-live-smoke-result.json:28-34` | The message is "Only N of '<part>' available; requested M", which tells the dispatcher what is available. `addReservation` comes after the check, so nothing changes on rejection. Test weakness: the Java tests only assert the message is non-blank (`PartsReservationApiTest.java:205-206`, `PartsReservationServiceUnitTest.java:124`), so a generic message would stay green. Only live smoke S1b pins the real text. This is not a code defect. Advice: pin the text in one Java assertion. |
| AC-04 | Pass | `PartsReservationService.java:68-77`; `ReservationView.java:8-9`; `feature-2-decisions.md:21-22` | The list returns id, jobId, partId, partName, quantity, status and createdAt. Listing for a non-SCHEDULED job is deliberate: it is allowed for any existing job (a human-accepted default, ADR Open question 4), and the code matches. |
| AC-05 | Pass | `PartsReservationService.java:83-92` | Release flips ACTIVE to RELEASED and does nothing for an already-released reservation, so a repeat returns 200 with no change. Nothing is stored to restore. On-hand is immutable. No path moves stock to another job. |
| AC-06 | Pass | `PartsReservationController.java:66-89`; `CreateReservationRequest.java:38-60`; `PartsReservationService.java:47-56` | Unknown part, job or reservation returns 404. Non-numeric or out-of-long path ids return 404 via `MethodArgumentTypeMismatchException`. A mistyped body partId returns 404. A bad quantity, a missing or null partId and unreadable JSON return 400. Every throw happens before `addReservation` or `setStatus`. |
| AC-07 | Pass | `backend/pom.xml:24-37`; `application.properties:1-8`; `parts-reservation.service.ts:13-41`; `environment.ts:3` | The pom has only web, validation and test starters. Grep of `backend/src/main` finds no JDBC/JPA/HTTP-client use and no datasource property. State is in `MockDataStore`, seeded in `@PostConstruct` (`MockDataStore.java:40-64`). Angular calls only the backend base URL. |
| AC-08 | Pass | `feature-2-parts-reservation.md:8,33-37`; `architecture-adr.md:254-260`; `traceability.md:263-288` | Every endpoint, class and field maps to an AC, an edge case, plan tasks T-01 to T-06, or a human-approved addendum (A2, A3), the B3/B4 designs, or the ratified review-fix list. Nothing from "Out of scope" exists: there is no release or adjust tool, no auto-release, and no persistence. `live_smoke.py` is evidence tooling for gate G10, not product behaviour (see DSN-02 for its trace gap). |

## 2. Quality audit

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| QL-01 | Pass | `PartsReservationController.java:28-35,37-64`; `PartsReservationService.java:21-28`; `MockDataStore.java:27-28`; `build-code-skill/SKILL.md:10-27` | Package-by-layer, constructor injection, `ResponseEntity<T>`, and `ApiError` for 400 and 404. Handlers are controller-local with no global advice, as the ADR requires. The one convention gap is that a non-numeric `/api/technicians/{id}/availability` id returns Spring's default body. That is documented (`tool-design.md:189`) and matches Feature 1. |
| QL-02 | Pass | `RequestText.java:13`; `CreateReservationRequest.java:42-43`; `PartsReservationService.java:47-48`; `QuantityRuleSingleSourceTest.java:30-39`; `parts-reservation.service.ts:21-29` | The quantity wording is single-sourced. Angular job loading delegates to `TechnicianService`, and there is no second copy. Residual: the `< 1` literal is written in both the DTO and the service. The DTO adds the integer-token rule on top, the service is the second line of defence, and both layers are tested at 0 (API test and service unit test). Advice: expose one `RequestText.isValidQuantity`. |
| QL-03 | Pass | `ServiceForgeApplication.java:17-29`; `application.properties:3-8`; grep of main sources | `serviceforge.cors.allowed-origin` is read by `corsConfigurer` at line 19. `server.address` is a framework property. I found no declared-but-unused property, method or class. The test seam `job_lock_entries` (`server.py:339`) is used (`test_guardrail.py:175-197`). |
| QL-04 | Fail (Hygiene) | `doc-consistency-result.json:10` (script clean); prose it cannot parse: `feature-2-decisions.md:73`, `:78`; `test-plan.md:29`; `Feature2IsolationTest.java:275` | Four stale statements. (1) `feature-2-decisions.md:73` says Feature 2's `pipeline-state.json` "still shows `tester-agent` and no `planning` stage". The re-created run state now shows `qa-agent` and `planning` (`pipeline-state.json:6-9,78`). (2) `:78` says the run state "does not contain" the review stage. It now has one (`pipeline-state.json:183-201`). (3) `test-plan.md:29` and (4) the test comment at `Feature2IsolationTest.java:275` call the check-order difference an "open item". ADR Addendum A1 (`architecture-adr.md:258`) and `feature-2-decisions.md:98` closed it. None of these misdescribes security or contract behaviour, so it stays Hygiene. Counts, line references and the stage list are verified correct. |
| QL-05 | Pass | `parts-reservation.component.ts:23-91`; `parts-reservation.service.ts:17-41`; grep of `frontend/src/app` for `http.` | The component calls its service and renders. All HTTP is in `services/`. The component sends what was entered and the backend owns validation. |
| QL-06 | Pass (accepted risk) | `risk-assessment-report.md:38` (T-8); `feature-2-decisions.md:83`; `server.py:298-324`; `test_guardrail.py:163-198` | The backend reservation list grows from caller actions. T-8 says "Accepted by the human on 2026-12-09 for the mock/training environment" in both the register and the decisions log, and names QL-06. The scope includes this target. The MCP lock table is bounded by reference counting and tested. Side effect to know: a job with more than 200 reservation rows, including released ones, makes the critic fail closed (`critic.py:16,165`). That is a consequence of T-8, so it is mock-only. |

## 3. Security review

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | `secrets-scan-result.json:2,4,15,18`; `secrets_scan.py:101-107` | `verdict` is clean. `head` equals bb03ad8. `filesScanned` is 184. "tracked" mode lists cached plus untracked, non-ignored files, so the working tree is covered, including the new `live_smoke.py`, the G10 result and `archive/`. `allowMarkers` is empty, so there is nothing to justify. My own regex grep of `backend/src`, `tools/`, `frontend/src`, `.mcp.json` and the workflow found no secret-like value. I cannot recompute `contentSha256` (no shell), so I cannot prove the scan came after the last edit of untracked files. |
| SEC-02 | Pass (accepted risk) | `risk-assessment-report.md:55` (C-3); `feature-2-decisions.md:101`; `application.properties:3-4`; `CorsConfigTest.java:79-82` | `reserve` and `release` have no authentication. C-3 reads "Accepted by the human on 2026-12-10 for the mock/training environment" in both the register and the decisions log. The control is loopback-only binding (tested). Production blocker 2 stays open. See the provenance note under CMP-06. |
| SEC-03 | Pass | `CreateReservationRequest.java:38-60`; `PartsReservationController.java:71-74`; `server.py:218-233`; `critic.py:145-148` | Quantity must be an integer token that fits `int` and is at least 1. partId must be an integer token within long range. Path ids are typed `Long`. The MCP checks ids to `MAX_ID`, windows by regex, and notes to at most 500 characters. The notes length check happens before any pattern scan; only the linear NFKC `normalize` runs first (`critic.py:145`). No free-text field exists on the reserve endpoint. |
| SEC-04 | Pass | `RequestText.java:10,22-32`; `PartsReservationController.java:73,83`; `ErrorEchoCapTest.java:37-67` | Echoed caller text is capped at 80 characters, with a surrogate-safe cut. The unreadable-body message is a fixed string. No stack trace or class name is returned. Note: framework errors (405, 415, unmapped URL) keep Spring's default body, which echoes `path` up to the Tomcat header limit (8 KB). The ADR accepted this (`architecture-adr.md:121`); it is bounded, not unbounded. |
| SEC-05 | Needs Human Decision | `server.py:248-250`; `feature-2-decisions.md:100`; `tool-design.md:126-131`; `security-design.md:91`; `risk-assessment-report.md:53` (C-1 covers customer PII only) | Customer names never reach MCP output: the brief copies only ids and times (`server.py:261-266`) and tests assert it. Technician names, sanitised and capped at 80 characters, are in the dispatch brief by design. The acceptance exists only in the decisions log plus the design documents, and the risk register has no entry for it. Tie-break 2 requires both places, so it cannot be a Pass (accepted risk). No code violation. |
| SEC-06 | Pass | `ServiceForgeApplication.java:17-29`; `application.properties:8`; `CorsConfigTest.java:46-77`; `PartsReservationController.java:47-64` | One explicit origin, read from the property, never `*`. Methods are GET, POST and OPTIONS. A POST `release` from an unlisted Origin returns 403 and changes nothing (tested). The JSON POST rejects plain form content types with 415. A cross-origin form post to the body-less `release` carries an Origin header, so it is blocked by the CORS check. |
| SEC-07 | Pass (accepted risk) | `server.py:478-518,417-465`; `critic.py:140-184`; `risk-assessment-report.md:32,45,57`; `feature-2-decisions.md:83,101` | The only agent path to a write is `reserve_part_for_job`, which runs the notes screen, then the per-job-locked ground-truth read, DUP-01 and CAP-01, then the budget, then the POST. Every error fails closed. Notes and backend text cannot change limits, quantity or tool choice. Backend text reaches the model only after sanitising, and only picks one of the fixed hints. Uncovered bypasses are each accepted in both documents. T-9 (direct REST by an agent with Bash) was accepted on 2026-12-09. T-2 (agent omits `jobNotes`) and B-2 (confirmation is host-side only) were accepted on 2026-12-10. All three are for the mock environment and remain production blockers. |
| SEC-08 | Pass | `server.py:349-415,467-518`; `g10-live-smoke-result.json:7-11` | Exactly three tools (two reads, one write) and no release or adjust tool. Caps (5 per call, 10 per process, 5 per job) and the lockout are enforced in code, not in the prompt. Live smoke S0 confirms the surface on the real process. |
| SEC-09 | Pass | `sanitize.py:13-21`; `server.py:165-215,412-413,458-459,535-536`; `critic.py:20-31` | Part names, technician names and backend messages are stripped of control, zero-width and bidi characters and are capped. `status` and `createdAt` are validated. Notes are never echoed: block text is the rule id plus a fixed sentence. Observation, not a Fail: the catalog resource passes `p["id"]` and `p["onHand"]` through without a type check (`server.py:535-536`). The real backend sends numbers there. Advice: apply `int()` as the brief does. |
| SEC-10 | Pass | `MockDataStore.java:125-132,178-182`; `PartsReservationService.java:45-65`; `server.py:420-452,516-518`; `test_guardrail.py:117-160` | In the backend, check and write sit in one `withPartsLock` section, and the raw accessors refuse to run without the lock. In the MCP server, the read, DUP/CAP, budget and POST run under one per-job lock, shielded from cancellation. The 50-thread backend test and the parallel MCP duplicate and cap tests exist. A UI write or a second MCP process can still race DUP/CAP, as the design states (T-3). The backend stock check stays atomic. |
| SEC-11 | Pass (accepted risk) | `c1-verify.yml:14,16,28`; `pyproject.toml:6,9`; `pom.xml:7-12`; `package.json:10-26`; `risk-assessment-report.md:58` | `@v4`/`@v5` tags, `ubuntu-latest` and `setuptools>=68` float. Spring Boot 3.2.5 and Angular 17 are old. C-5 is "Accepted by the human on 2026-12-09 for the mock/training environment" in both the register and the decisions log (`feature-2-decisions.md:83`). It names SEC-11 and the old versions. `mcp==2.3.0` and `tiktoken==0.9.0` are pinned. Note: Python transitive dependencies have no lock file, which C-5 does not name explicitly. |

## 4. Compliance

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| CMP-01 | Pass | `TechnicianAvailabilityService.java:31,70-100`; `server.py:385-388`; `Feature2IsolationTest.java:120-179`; `feature-2-decisions.md:99`; `architecture-adr.md:259` | Grep of `backend/src/main` shows `TRAVEL_BUFFER_MINUTES` only in `TechnicianAvailabilityService`. No Feature 2 source references it, and the Python side only relays `bufferMinutes`. The `bookJob` interval formula is unchanged and half-open. `checkAvailability` is the B3 s.9 adapter (it applies Feature 1's own overlap function and picks the earliest conflict). It is covered by the human decision of 2026-12-10, ADR A2 and the checklist's CMP-01 text. The 11 original boundary tests remain (`TechnicianAvailabilityServiceTest.java:32-128`). |
| CMP-02 | Pass | `critic.py:15,140-161`; `server.py:480-518,417-465`; `test_guardrail.py:62-114,200-297` | Notes are forwarded verbatim, with a 500-character cap on the raw and normalised form. A critic block, error, timeout or unreadable read makes no write and spends no budget. Block messages carry rule ids only. Notes are never sent to the backend, logged or stored (no logging in the package). `notesScreened:false` is returned when notes are omitted. Three blocks lock writes. Human confirmation is host-side and separate (accepted risk B-2). The required structural tests exist. |
| CMP-03 | Pass | `git status` snapshot; no `memory_pipeline/` file modified | Not applicable. No memory code changed in this feature. |
| CMP-04 | Pass | `pom.xml:24-37`; `MockDataStore.java:40-64`; constructors in the controllers and services; `PartsReservationController.java:66-89` | No database or external service. Data is seeded in memory. Production code uses constructor injection (field `@Autowired` appears only in tests). 400 and 404 return `ApiError`. |
| CMP-05 | Pass | `feature-2-decisions.md:7-105` against the code | Every entry is traceable. Derived availability and the single lock: `PartsReservationService.java:101-103`, `MockDataStore.java:125`. The accepted defaults (409 not-booked, 200 repeat release, list and release for any job, copy-based `findJobStatus`): `PartsReservationService.java:53-56,68-92`, `MockDataStore.java:106-122`. The MCP boundary and B4 limits: `server.py:74-110,478-518`. Ratified hardening: `client.py:13-14,35-52`, `server.py:29,34`, `critic.py:94`. Review-fix items: `RequestText`, the CORS property, `server.address`, `JobLocks`. `stages.json:51-60` (`maxReviewRounds` 2). Superseded entries are marked. |
| CMP-06 | Needs Human Decision | `pipeline-state.json:22,54,156,183-201,366-394`; `state.py:839,1302`; `stages.json:3-61`; `feature-2-decisions.md:96,102`; `archive/pipeline-state.run1-legacy.json:22,54,122` | Not a Fail: no required approval is missing, and the `review` stage is correctly pending (`pipeline-state.json:191-195`). The three approvals (requirements, architecture-review, verification) are labelled responder "human" with a quoted sentence. They are not self-approved on the agent's authority. The state cannot prove that, though, because `--responder` defaults to "human" (`state.py:1302`). All three records were written within three seconds in one backfill batch (`approvalRecordedAt` 22:08:54Z to 22:08:56Z, `:23,55,157`). The evidence is a blanket sentence that names no stage, and the Coordinator applied it. The verification record also says "Re-approved on the current qa-agent evidence". Only a person can confirm that. Details and options are in the next section. Planning and implementation are `approvalRequired:false` and are marked completed by backfill, openly (`pipeline-state.json:91,124`). `plan-check.md` does not exist, though `orchestration.md:201,205` lists it for planning. |

## 5. Design alignment

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| DSN-01 | Pass | `architecture-adr.md:38-48,87-121,254-260`; `PartsReservationService.java:45-65`; `PartsReservationController.java:47-89` | I checked the check order (quantity 400, job, part, not-booked 409, stock 409; ADR A1 records job-before-part), the statuses (201, 200, 400, 404, 409), the JSON-token quantity rule, partId missing = 400 and mistyped = 404, controller-local handlers, and no `ObjectMapper` change. `findJobStatus` is copy-based with null-safety (`MockDataStore.java:106-122`). Entities do not escape the lock. All match, or the difference is recorded in A1, A2 or A3. |
| DSN-02 | Fail (Hygiene) | `doc-consistency-result.json:10` (clean); `traceability.md:14,127-220` (no `live_smoke` row); `implementation-plan.md:3-8` | Plan tasks T-01 to T-06 are all delivered (backend, Angular, tests, verification; plan-check absence is under CMP-06). Gap: `tools/serviceforge_dispatch_mcp/live_smoke.py` is new (untracked) and has public elements (`Session`, `backend`, `active_units`, `record`, `main_async`, `main`) with no row in the traceability table or the plan. Only the risk report and README mention it. The script's line-reference check could not catch this. Advice: add one traceability row citing risk gate G10 and `security-design.md:157-170`. |
| DSN-03 | Pass | `security-design.md:37-40,103-115,130-134,148-153`; `tool-design.md:104-117,130-141,162-165`; `server.py:240-295,483-516`; `critic.py:15-32` | Promises checked in code: length enforced in code (not a schema); the check order; the 8 s critic deadline; the 200-item cap; the 404 passthrough; CRT-ERR not counting toward lockout; at most 10 technicians; brief under 2048 bytes with jobs dropped first; one part per call; no retry; fail closed; read-only profile. The designs promise restraint on logging, and the package has no logging at all. Host-side token ceilings are stated as not built. |
| DSN-04 | Pass | `PartView.java:4`; `ReservationView.java:8-9`; `TechnicianAvailabilityView.java:4-5`; `models.py:8-32`; `parts-stock-tool.md:36-69,107-112`; `g10-live-smoke-result.json:13-17` | Field names and types match between the REST views, the Python models and the contract document. Statuses match the contract: 201, 400, 404, 409. Live smoke S0b and S1 confirm the real shapes end to end, including `createdAt`. |
| DSN-05 | Pass | `stages.json:6,14-15,24-25,35,44,53`; `pipeline-coordinator.md:4`; `.claude/agents/` listing | Owners are ba-agent, architect-agent, design-review-agent, developer-agent, qa-agent and review-agent. All six are in the `Agent(...)` list and each has an agent file. `bugfix` and `reservation-critic-agent` are also listed and present. |
| RM-01 | Pass | `risk-assessment-report.md:31-58`; `critic.py:163-184`; `test_critic.py:8-85`; `server.py:298-324,420`; `application.properties:4`; `CorsConfigTest.java:79-82`; `token_cost_estimate.py:37-38` | Mitigations spot-checked: technical T-1 (corpora: 36 attacks and 26 benign, which I counted), T-3 and T-4 (lock held read-through-POST, fail-closed, live smoke S1b); T-8 (`JobLocks`); T-7 (the script asserts and exits non-zero). Business B-1 (caps, DUP/CAP). Compliance C-1 (customer names never emitted) and C-3 (loopback binding, tested). Items marked "not built" (C-2 audit log, token ceilings) are stated as unbuilt, not claimed. |
| RM-02 | Pass | `risk-assessment-report.md:79-80`; `validation-results.md:12-16,27-40,92`; `g10-live-smoke-result.json:2-3` | G9 gives backend 115 (71 + 32 + 12), MCP 98 (91 + 4 + 3), pipeline and memory 39, registry and secrets 16, review tooling 34. All equal the current numbers and my source counts. G10 "9 of 9" equals the result file. No pending gate is shown as passed. The only pending item is the human's review approval, which the report does not claim. |
| RM-03 | Pass | `risk-assessment-report.md:84-98` | The verdict is "GO for the mock/training environment; NO-GO for production", which matches this review's target. Blockers 1 to 7 are listed as open, and none is claimed closed. |

## Needs human decision

1. **CMP-06: do the three recorded gate approvals stand?** `pipeline-state.json:22,54,156` records approvals for requirements, architecture-review and verification. They rest on one sentence ("I explicitly give approval on any human pending decisions"), applied by the Coordinator in a batch with the CLI's default responder "human".
   - **Reason this is not a Fail:** the entries exist, quote a person and say plainly that they are a backfill. The original 2026-12-08 approvals, recorded minutes apart in the archived run, are preserved (`archive/...:301-320`).
   - **Gaps in the new records:**
     - The sentence names no stage.
     - The requirements record says "Spec and criteria stand as written" (`:22`), although the spec's In scope text and artifacts block were amended the same day (`feature-2-parts-reservation.md:8,33-37`).
     - The verification record is a fresh approval of evidence the human has not been shown stage by stage.
     - `approvalRecordedAt` is 2026-12-09T22:08Z against evidence dated 2026-12-10 (probably a time-zone difference).
   - **Options:**
     - (a) The human states in the session that the sentence covers these three gates and the amended spec. The Coordinator then records that via the state CLI.
     - (b) The human re-approves each gate separately.
     - (c) The human rejects the backfill. The stages are then reopened and re-approved before ship.
   - **Scope of the same provenance:** the 2026-12-10 risk acceptances (C-3, T-2, B-2) and the AC-08, CMP-01, DSN-01 and SEC-05 decisions share it. I treated them as valid under tie-break 2 because each entry carries "Accepted by the human on 2026-12-10" in both places. A single written ratification would close all of them.
   - **Also open:** the human's own Ship approval on the `review` stage stays pending by design.
2. **SEC-05: technician names in the dispatch brief.** The acceptance is recorded in the decisions log (`:100`) and the approved designs but not in the risk register. Options:
   - (a) Add a one-line risk-register entry reading "Accepted by the human on 2026-12-10 for the mock/training environment". This turns SEC-05 into Pass (accepted risk).
   - (b) Treat the human-approved designs (`tool-design.md:126-131`, `security-design.md:91`) as sufficient and say so.
   - (c) Remove technician names from the brief and use ids only.

## Failures

Both are Hygiene and do not by themselves make the report No-Ship.

- **QL-04.**
  - Code path it catches: stale prose about the run state and an "open item" that is already closed.
  - Smallest fix: update `feature-2-decisions.md:73` and `:78` to say the run state was re-created with six stages and that `review` is pending. Remove "open item" from `test-plan.md:29` and from the comment at `Feature2IsolationTest.java:275` (cite ADR A1).
- **DSN-02.**
  - Code path it catches: `tools/serviceforge_dispatch_mcp/live_smoke.py` (the G10 harness) has no traceability row.
  - Smallest fix: add one row to `traceability.md` for the file, citing risk gate G10 and `security-design.md` section 7.1.

## Totals

- Pass: 35. This includes 7 carried by accepted-risk entries (QL-06, SEC-02, SEC-07, SEC-11; CMP-01 and AC-08 are Pass by recorded human decision) and 1 not-applicable (CMP-03).
- Fail: 2 (both Hygiene: QL-04, DSN-02).
- Needs Human Decision: 2 (SEC-05, CMP-06).
- Total items: 39.
- Blocking Fails: 0.

## Recommendation

**Ship for the mock/training environment: recommended, conditional on the human resolving the two Needs Human Decision items.**

- **Why.** There are zero Blocking Fails. The code path matches every acceptance criterion and the ADR. The live smoke against the real backend passed, and the secrets scan is clean at bb03ad8. The measured test counts equal the sources.
- **Fix before merge (Hygiene).** QL-04 and DSN-02.
- **Not production-ready.** Production blockers 1 to 7 are open (`risk-assessment-report.md:88-96`): server-side notes, authentication and audit log, host-side confirmation, backend-side DUP/CAP, a broader screen and data agreement, and revisiting T-8 and C-5. Accepted risks T-2, T-8, T-9, B-2, C-3 and C-5 must be revisited before any production use.
- **Other observations (not checklist failures).**
  - AC-3's message text is pinned only by the manual live smoke, not by a Java assertion.
  - `plan-check.md` was never produced for the planning stage.
  - The catalog resource passes `id` and `onHand` through unchecked.

Recommendation only: a human owns the ship decision.

STATUS: DONE

---

## Coordinator note (added after the report)

- **Follow-up delta re-review:** `feature-2-parts-reservation-review-delta-final.md` re-checked the fixes made in response to this report: DSN-02 (traceability row for `live_smoke.py`), SEC-05 (accepted as risk C-6 in both places), the AC-3 conflict message now pinned by two Java assertions (a planted "Conflict" message makes both fail), and four of the stale statements behind QL-04. It returned **0 Blocking Fails, 1 Hygiene Fail, 1 Needs Human Decision (CMP-06)**.
- **After that delta:** the remaining stale "open item" wording in `feature-2-decisions.md` (lines 59 and 67) and `traceability.md` (F-01) was corrected, so QL-04 has no known open statement; this was not re-reviewed (the delta reviewer named exactly those three places).
- **CMP-06 stays with the human:** whether the recorded gate approvals stand, and the `review` stage's Ship approval. Neither was recorded by the Coordinator.


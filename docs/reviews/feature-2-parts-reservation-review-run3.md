> **Run 3, independent review after the run 2 fixes** (told not to read earlier reports). Saved verbatim by `pipeline/shared/save_review_report.py` from agent a026eac1fc5df9360 (report SHA-256 9a45edc0d900fbea); nothing below the line was edited.

---

# Review: feature-2-parts-reservation

Commit named for SEC-01: 678f070 (the working tree holds uncommitted changes, and the scan covered the working tree). Target environment: the mock/training environment. Date: 2026-12-09.

The checklist was read first, at `.claude/rules/review-checklist-rule.md`. I did not read anything under `docs/reviews/` except `secrets-scan-result.json`. I could not run the suites. Test counts below come from counting test methods in the sources.

Test counts match `pipeline/feature-2-parts-reservation/validation-results.md`:
- Backend: 106 `@Test`/parameterised methods. The two parameterised methods in `TechnicianAndJobControllerTest.java:202,238` expand to 7 CSV rows plus 4 value rows, which gives 115 executions.
- MCP: 98 test methods.
- Pipeline state and memory: 36. Registry and secrets scan: 16.

**This code is not production-ready.** The risk report itself says NO-GO for production (`pipeline/feature-2-parts-reservation/risk-assessment-report.md:10,86-97`).

## 1. Story verification

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| AC-01 | Pass | `PartsReservationService.java:101-103`; `MockDataStore.java:35-37,161-167,170-176`; `Part.java:9-16` | Available quantity is derived on every read as on-hand minus the ACTIVE sum. `Part` has no setter. The only write that lowers availability is `addReservation`, called after the `quantity > available` check inside the lock (`:57-62`). `Reservation.setStatus` has one caller, `release` (`:88`). I found no path to a negative value. |
| AC-02 | Pass | `PartsReservationService.java:45-65`; `PartsReservationController.java:47-54`; `CreateReservationRequest.java:38-60` | Quantity must be an integer token that fits an int and is at least 1. The job must exist, the part must exist, and the job status must be SCHEDULED (ADR A1). The reservation is created ACTIVE with jobId and partId, and returns 201. Availability falls by exactly the quantity because it is derived. |
| AC-03 | Pass | `PartsReservationService.java:57-61` | The 409 message reads "Only N of '<part>' available; requested M". Every failure throws before `addReservation` (`:62`), so no reservation is created and no stock changes. |
| AC-04 | Pass | `PartsReservationService.java:67-77`; `ReservationView.java:8-9`; ADR Q4 (`architecture-adr.md:216-223`); `pipeline-state.json:54` | Each entry carries part id, part name, quantity and status. A job that is not booked is listed deliberately. This is the ADR Q4 default, and the human approved all five ADR defaults. A cancelled or unknown job behaves as the ADR says. |
| AC-05 | Pass | `PartsReservationService.java:83-92` | Release flips ACTIVE to RELEASED under the lock. A repeat release returns 200 and changes nothing. On-hand quantity is never written, and nothing moves stock to another job. |
| AC-06 | Pass | `PartsReservationController.java:50-52,66-89`; `CreateReservationRequest.java:38-60`; `PartsReservationService.java:47-52,85-86` | Unknown part, job or reservation gives 404. A non-numeric or out-of-range path id gives 404 (`:71-74`). A mistyped body partId gives 404 and a missing one gives 400. Invalid quantity gives 400. 409 covers not-booked and insufficient stock. No write happens before the last check. |
| AC-07 | Pass | `backend/pom.xml:24-38`; `application.properties:1-8`; `MockDataStore.java:30-64`; `frontend/src/environments/environment.ts:3` | The only dependencies are web, validation (used by `BookJobRequest.java:3-19` and `JobController.java:25`) and test. There is no datasource. Seed data is in memory. The Angular code calls only localhost:8080. |
| AC-08 | Needs Human Decision | Spec `feature-2-parts-reservation.md:8-9,33-37`; `TechnicianController.java:54-78`; `traceability.md:251` (F-03); `feature-2-decisions.md:85` | Nothing from "Out of scope" exists: there is no stock adjustment, no auto-release, and the MCP has no release tool. But the availability endpoint, the MCP server, the critic, `JobLocks` and the CORS and `RequestText` additions map to no AC, edge case or plan task T-01..T-06. They map only to the B3 and B4 designs. The spec's artifact list was amended (uncommitted) and "In scope" was not. |

## 2. Quality audit

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| QL-01 | Pass | `PartsReservationController.java:31-35,37-64`; `PartsReservationService.java:24-28`; `ServiceForgeApplication.java:17-20` | Layers are model, data, service, controller and dto. Constructor injection is used. Responses are `ResponseEntity<T>`, with `ApiError` for 400, 404 and 409. Controller-local handlers are deliberate (ADR item 5). |
| QL-02 | Pass | `RequestText.java:13`; `CreateReservationRequest.java:43`; `PartsReservationService.java:48`; `QuantityRuleSingleSourceTest.java:30-39`; `parts-reservation.service.ts:21-29`; `technician-calendar.component.ts:25,43` | The quantity message has one definition, and a test pins that both layers use it. Angular job loading delegates to `TechnicianService`, and the calendar component does not copy it. Advisory: the threshold `< 1` is a literal in both `CreateReservationRequest.java:42` and `PartsReservationService.java:47`. A named constant would make it single-sourced. |
| QL-03 | Pass | `ServiceForgeApplication.java:17-27`; `application.properties:3-8`; `Feature2IsolationTest.java:43-54` | The CORS property is read where CORS is set, and `CorsConfigTest.java:39-50` proves it. `server.address` is consumed by Spring. `spring-boot-starter-validation` is used by Feature 1. I found no unused declared method, class or property. `server.job_lock_entries` (`server.py:339`) is a test seam that exists only for tests. |
| QL-04 | **Fail** | `traceability.md:9,259`; spec `feature-2-parts-reservation.md:12-37,50-56`; `AGENTS.md:25`; `pipeline/stages.json:51-59` | Stale statements. (a) `traceability.md:9` cites the acceptance criteria as "l.44-50", but they are now lines 50-56. (b) F-11 (`traceability.md:259`) says the spec's artifact list omits `RequestText.java`, `ServiceForgeApplication.java` and the MCP; the spec now lists them (`spec:33-37`). (c) `AGENTS.md:25` lists the registered stages without `review`, which `stages.json:51-59` registers. |
| QL-05 | Pass | `parts-reservation.component.ts:23-91`; `parts-reservation.service.ts:13-41` | The component only renders and delegates. All `HttpClient` use is in `services/`. |
| QL-06 | Pass | `MockDataStore.java:36,161-167`; `server.py:298-324`; `client.py:14`; `risk-assessment-report.md:38`; `feature-2-decisions.md:83` | The reservation list grows without bound, and `activeQuantityFor` scans all of it. Risk T-8 covers this: "Accepted by the human on 2026-12-09 for the mock/training environment", with a revisit before production. The scope matches this target, and the risk report and decisions log agree. The MCP lock table is reference-counted and tested (`test_guardrail.py:163-198`). Responses are capped at 1 MB. Advisory: acceptance provenance is prose only and is not in `pipeline-state.json`. |

## 3. Security review

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | `docs/reviews/secrets-scan-result.json:2-19`; `pipeline/shared/secrets_scan.py:101-108,133-157` | `verdict` is "clean", `head` is "678f070" (equal to the named commit), and `filesScanned` is 168. The mode is `tracked`, which the script defines as tracked plus untracked non-ignored files, so it covers the working tree. `allowMarkers` is empty, so there is nothing to validate. My grep found the marker text only in scanner fixtures and docs (`pipeline/tests/test_secrets_scan.py:60,64`, `secrets_scan.py:7`). I could not recompute `contentSha256`. The scanner has no entropy scan. |
| SEC-02 | Needs Human Decision | `PartsReservationController.java:47,61`; `risk-assessment-report.md:55` (C-3); `feature-2-decisions.md:85` | There is no authentication on reserve or release. C-3 records "no authentication and authorisation", with mitigations of loopback binding (`application.properties:4`) and a stdio MCP. Unlike T-8, T-9 and C-5, C-3 does not say a human accepted it. The decisions log lists "SEC-02 authentication for the mock environment" as an open human decision. |
| SEC-03 | Pass | `CreateReservationRequest.java:38-60`; `server.py:49-66,218-233`; `critic.py:145-148`; `client.py:14` | Quantity and partId are type- and range-checked. Path ids are `Long`. There is no free-text field in the backend. MCP ids are capped at `MAX_ID`, windows are regex-validated, and notes are length-checked in code. Advisory: `critic.py:145` normalises the full note before the length check at `:146`. Reordering it would stop a huge note being processed before rejection. |
| SEC-04 | Pass | `RequestText.java:10-32`; `PartsReservationController.java:73,83`; `CreateReservationRequest.java:57`; `ErrorEchoCapTest.java:37-67` | Echoed caller text is capped at 80 characters, with surrogate-safe cutting. Unreadable bodies get a fixed message. Other messages carry only `Long` ids, seeded part names or enum values. Advisory: Spring Boot's default error body for unmapped routes, 405 and 415 echoes the request path, bounded only by the header limit. |
| SEC-05 | Needs Human Decision | `server.py:248-250,240-295`; `tool-design.md:126-131`; `security-design.md:152`; `feature-2-decisions.md:85` | Customer names are never emitted (`build_brief` never reads `customerName`). There is no logging in the backend or MCP. The dispatch-brief resource returns sanitised technician names, which no acceptance criterion requires. The B3 design requires them, and the decisions log lists "SEC-05 technician names in the dispatch brief" as an open item. |
| SEC-06 | Pass | `ServiceForgeApplication.java:17-27`; `CorsConfigTest.java:39-82` | Exactly one origin is allowed, read from a property, never `*`. Only GET, POST and OPTIONS are allowed. An unlisted origin on the bodyless `POST .../release` gets 403 and changes nothing (`:59-77`). The reserve endpoint also needs `application/json`. Advisory: a property value of `*` is not rejected. |
| SEC-07 | Pass | `server.py:478-518,417-465`; `critic.py:140-188`; `risk-assessment-report.md:57` (T-9); `feature-2-decisions.md:83` | Every MCP reserve passes the notes screen, then a ground-truth critic read with DUP/CAP checks, under the per-job lock, and fails closed. Nothing from notes or the backend changes the limits, the quantity or the tool choice. Backend text only selects one of three fixed hints. Direct REST writes by agents with Bash bypass the critic. T-9 covers this with "Accepted by the human on 2026-12-09 for the mock/training environment", and it names production blocker 6. Caveats: (1) human confirmation is host-side and unenforced by repo config (`.claude/settings.json:1-15` has no permission rule; risk B-2); (2) T-9 names developer-agent, qa-agent and bugfix but not the Coordinator, which also has Bash (`.claude/agents/pipeline-coordinator.md:4`); (3) omitting `jobNotes` skips the screen (T-2, a production blocker, not an accepted risk). |
| SEC-08 | Pass | `server.py:349-518`; `test_server.py:49-77` | There are exactly three tools (two reads and one write) and no release or adjust tool. Per-call, process and per-job caps are enforced in code before any HTTP call. A test asserts the tool surface. |
| SEC-09 | Pass | `sanitize.py:13-21`; `server.py:165-215,412-415,456-459,522-539`; `critic.py:186-190` | Backend strings are control-stripped, whitespace-collapsed and capped at 80 or 300 characters. Status and `createdAt` are validated. Block messages use rule ids and fixed text. Notes are never echoed or forwarded; the POST body is `{partId, quantity}` only. Advisory: the catalog's `partId` and `onHand` are passed through without type validation. |
| SEC-10 | Pass | `PartsReservationService.java:45-65`; `MockDataStore.java:125-132,178-182`; `server.py:417-465,516-518`; `PartsReservationConcurrencyTest.java:59,143`; `test_guardrail.py:117-160` | The backend check and write run in one `ReentrantLock` section, and the raw accessors refuse to run without the lock. The MCP holds the per-job lock from the critic read through the POST, shielded from cancellation. Tests cover 50 racing threads and parallel duplicates. |
| SEC-11 | Pass | `c1-verify.yml:14-17,27-28,32`; `backend/pom.xml:7-12`; `pyproject.toml:6,9`; `frontend/package.json:10-26`; `risk-assessment-report.md:58` (C-5) | Floating items exist: `@v4` and `@v5` action tags, `ubuntu-latest`, `setuptools>=68`, and Angular caret ranges. Spring Boot 3.2.5 and Angular 17 are old. C-5 records each as "Accepted by the human on 2026-12-09 for the mock/training environment", with an end-of-life note and a pre-production action. `mcp==2.3.0` and `tiktoken==0.9.0` are pinned, and `package-lock.json` is committed. Python transitive dependencies have no lockfile, which C-5 does not mention. |

## 4. Compliance

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| CMP-01 | Needs Human Decision | `PartsReservationService.java` (no buffer reference); `Feature2IsolationTest.java:120-179`; `TechnicianAvailabilityService.java:75-100`; spec `:35,72`; `feature-2-decisions.md:85` | The core parts code never touches the buffer, and a source scan plus an availability-unchanged test prove it. But the spec's own artifact list (`:35`) names `TechnicianAvailabilityService` and `TechnicianController`. In the B3 additions, `checkAvailability` reads `TRAVEL_BUFFER_MINUTES`, and `hasReservationOverlap` was refactored into `overlapsWithBuffer`. Behaviour is preserved and covered by `TechnicianAvailabilityServiceTest.java:139-200`. If the human classes these as Feature 2 sources, the item is a Fail on its letter. |
| CMP-02 | Pass | `critic.py:15,140-190`; `server.py:482-518,442-452`; `test_guardrail.py:62-114,200-312`; `test_critic.py:8-74` | Notes are forwarded unmodified (a 500-character note passes intact, `test_guardrail.py:107`). Anything over 500 characters is blocked by INJ-07. A critic block, error or timeout makes no POST and spends no budget. Three blocks lock writes. Block messages carry no note text. The attack corpus holds 36 cases and the benign corpus 26, matching the report. Human confirmation is stated in `INSTRUCTIONS`, the tool description and the prompt, but it is host-side and cannot be enforced by the server. |
| CMP-03 | Pass (not applicable) | git status lists no `memory_pipeline/` change; `pipeline/rules/memory-retention-rule.md:3` | No code that reads or writes long-term memory changed in Feature 2. |
| CMP-04 | Pass | `pom.xml:24-38`; `MockDataStore.java:40-64`; `PartsReservationController.java:33-35`; `ApiError.java:3-14` | No database or external service. Data is seeded mock data. Constructor injection is used. Errors use the 400, 404 and 409 `ApiError` shape. |
| CMP-05 | Pass | `feature-2-decisions.md:7-86` against `MockDataStore.java:125-132`, `PartsReservationService.java:45-92`, `server.py`, `critic.py`, `stages.json`, `.claude/settings.json`, `.githooks/pre-commit`, `secrets_scan.py` | Every entry has a trace in code or config. The order-of-checks item is recorded as an open item at `:59-60` rather than closed (see DSN-01). |
| CMP-06 | Needs Human Decision | `pipeline-state.json:6-8,20-23,52-55,119-124,294-321`; `stages.json:33-59`; `feature-2-decisions.md:85` | The requirements, architecture and verification approvals are recorded by responder "human", with generic evidence. The state predates the `planning` and `review` stages and still names `tester-agent`. The verification approval (`:122-123`, 54 tests, 2026-12-08) predates the qa-agent run and the C2 fixes, so it does not cover the current 115-test evidence. The review gate is pending, as expected. The three risk acceptances dated 2026-12-09 are recorded only in prose, not in the state CLI. |

## 5. Design alignment

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| DSN-01 | Needs Human Decision | `architecture-adr.md:41-45,129-132`; `PartsReservationService.java:50-52`; `feature-2-decisions.md:59-60`; `traceability.md:249-250` (F-01, F-02) | HTTP statuses and the rest of the ADR are implemented as written. Two differences remain. (1) The ADR lists "find the part, find the job status", but the code looks up the job first. This changes only which 404 message wins when both ids are unknown. The decisions log records it as open, not resolved. (2) ADR item 7 forbade editing `TechnicianAvailabilityService`, and the human-approved B3 design did. Options for each: amend the ADR, or change the code. |
| DSN-02 | **Fail** | `traceability.md:136,146,206-208,252-253,258`; `client.py:13-14,35-37,51-52`; `server.py:29,221-222`; `RequestText.java:7-32`; `validation-results.md:19` | The developer's own table lists UNTRACED public elements with no ADR, plan or design line. These are the loopback host check, `MAX_RESPONSE_BYTES`, the no-redirect and no-proxy handlers, `SERVICEFORGE_BASE_URL` and `MAX_ID` (F-04, F-05). The review-fix elements (`RequestText`, the CORS bean, `server.address`, `JobLocks` reference counting) carry only a review-finding id (F-10). T-01 to T-06 are delivered, but T-06's "Angular build passes" has no verbatim output in `validation-results.md:19` ("not re-run here"). |
| DSN-03 | Pass | `server.py:496-518,417-465`; `critic.py:15-16,163-184`; `client.py:14,43-47`; `server.py:289-295` | These documented behaviours exist: fail-closed on every critic error path, the 5-second timeout and 8-second deadline, the 200-item cap, the 2,048-byte brief cap, the read-only profile, the lockout, `notesScreened` and the output shapes. The brief and tool-design promises I read all exist. The tool-design line "Logging: tool name and outcome only" sits under "must NOT". The code logs nothing, which is consistent with it. |
| DSN-04 | Pass | `PartView.java`, `ReservationView.java:8-9`; `PartsReservationService.java:54-60`; `parts-stock-tool.md:36-87`; `models.py:8-32`; `ContractShapeTest` (8 methods) | Field names, types, statuses (201, 400, 404, 409) and message strings match the contract document and the Python models. Advisory: `parts-stock-tool.md:83` says fractional or missing quantity gives "quantity must be a whole number of at least 1". The real error is the framework's validation message naming the field (`test_server.py:200-207`). |
| DSN-05 | Pass | `stages.json:4-59`; `pipeline-coordinator.md:4`; `.claude/agents/*`; `.github/agents/review-agent.agent.md`; `test_registry_consistency.py:48-87` | Every owner and participant (ba-agent, architect-agent, design-review-agent, developer-agent, qa-agent, review-agent) is in the Coordinator's `Agent(...)` list, has an agent file and a Copilot counterpart. `tester-agent` is not in the registry. |
| RM-01 | Pass | T-8 `server.py:298-324`, `test_guardrail.py:163-198`; B-1 `server.py:496-502`; C-3 `client.py:43-47`, `application.properties:4`, `CorsConfigTest.java:79-82`; T-9 `PartsReservationService.java:57-62`; T-4 `critic.py:163-184`; G1 `test_guardrail.py:117-135` | One mitigation per category was checked in code or tests, and each exists. |
| RM-02 | Pass | `risk-assessment-report.md:79-80,101-102` against `validation-results.md:12-16,27-66` | The G9 numbers (backend 115, MCP 98, pipeline and memory 36) equal the verbatim output and my own count. G10 is shown as PENDING, not passed. Advisory: G9 omits the 16 registry and secrets tests that `validation-results.md:15` lists. |
| RM-03 | Pass | `risk-assessment-report.md:84-97` | The verdict is conditional GO for mock and NO-GO for production, which matches this target. No blocker is claimed closed. Advisory: T-8 and C-5 say "revisit before production" (`:38,:58`), but the "Blockers for production (all must close)" list (`:88-95`) omits them. Only T-9 appears (#6). The report's own GO is "subject to G10 passing" (`:86`), and G10 has not been run. |

## Needs human decision

1. **AC-08 (scope):** Do the B3/B4 additions (availability endpoint, MCP server, critic, `JobLocks`, CORS and echo-cap fixes) belong to Feature 2?
   - (a) Amend the spec's "In scope" and plan to adopt them, with human sign-off.
   - (b) Record B3/B4 as authority in the decisions log.
   - (c) Split them into a separate feature.
2. **SEC-02 (no authentication):** Does C-3 count as accepted for the mock environment?
   - (a) The human records acceptance in the C-3 row, as was done for T-8, T-9 and C-5. This turns the item into a Pass.
   - (b) Add a shared-secret header or similar on reserve and release.
3. **SEC-05 (technician names in the brief):** The B3 design requires names in the dispatch-brief resource.
   - (a) Accept them.
   - (b) Emit `technicianId` only and let the host resolve names.
4. **CMP-01 (45-minute buffer rule):** Is the B3 availability adapter a "Feature 2 source" under this rule?
   - (a) No: it is a read adapter in Feature 1 files, and the rule file's "Applies to" governs it, with its tests already present.
   - (b) Yes: then this is a Fail and the adapter must move out of Feature 2.
5. **CMP-06 (gates):** Re-record verification approval against the qa-agent and C2 evidence (115, 98 and 36 tests). Decide whether `pipeline-state.json` needs the `planning` and `review` stages. Record the 2026-12-09 risk acceptances through the state CLI.
6. **DSN-01 (check order, ADR 7):** Amend the ADR to "job, then part" and add an ADR addendum that B3 s.9 supersedes ADR item 7, or change the code to "part, then job".

## Failures

1. **QL-04 (stale statements).**
   - Catches: documents that no longer match the code or the spec.
   - Smallest change: edit `traceability.md:9` (acceptance criteria are lines 50-56), edit F-11 at `traceability.md:259` (the spec list is updated), and add `review` to the stage list in `AGENTS.md:25`.
2. **DSN-02 (untraced public elements, T-06 evidence).**
   - Catches: hardening code with no design line behind it: `client.py:13-14,35-37,51-52` and `server.py:29,221-222`, plus the review-fix elements (F-10).
   - Smallest change: the human either ratifies F-04, F-05, F-06 and F-10 by adding design or ADR addendum lines (for example B3 s.8 and a plan row), or removes those elements.
   - Also paste the verbatim `npm run build` output into `validation-results.md`, which says the build was "not re-run here" (`:19`).

## Totals

Pass 31 (includes CMP-03 as not applicable), Fail 2, Needs Human Decision 6. Total 39.

## Recommendation

**No-Ship.** Two Fails: QL-04 and DSN-02. Both are documentation and traceability issues, not behavioural bugs. The backend, MCP and guardrail code I read matches the acceptance criteria. The two Fails clear with a small, bounded edit and a human ratification.

Context for the human:
- Six items need a human decision: AC-08, SEC-02, SEC-05, CMP-01, CMP-06 and DSN-01. If the human rules CMP-01 as "yes", that item also becomes a Fail.
- The risk report's GO for the mock environment is "subject to G10 passing". G10 is the live stdio smoke test, and it has not been run (`risk-assessment-report.md:80`).
- The accepted risks T-8, T-9 and C-5 are recorded consistently in the risk report and the decisions log. T-8 and C-5 are missing from the report's production-blocker list, and the acceptances are not in `pipeline-state.json`.
- The code is **not production-ready**. The report lists six production blockers: server-side notes, authentication plus an audit log, host-side confirmation display, a global quota, a broader screen corpus with a data-processing agreement, and backend enforcement of the DUP/CAP rules.

Recommendation only: a human owns the ship decision.

STATUS: DONE

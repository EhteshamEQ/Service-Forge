> **Run 4, independent review after the run 3 fixes and the DSN-02 ratification** (told not to read earlier reports). Saved verbatim by `pipeline/shared/save_review_report.py` from agent ac52f1819d1838acd (report SHA-256 217740a3fc2154b3); nothing below the line was edited.

---

# Review: feature-2-parts-reservation

- Commit named by the Coordinator: `678f070`. The working tree holds uncommitted changes, and the code under review is in them.
- Target environment: mock/training. **The code is not production-ready.** See Recommendation.
- Date: 2026-12-10.
- Standard: `.claude/rules/review-checklist-rule.md`, read in full before any code.
- Independence: I read only `docs/reviews/secrets-scan-result.json` under `docs/reviews/`. I saw earlier report filenames in a directory listing and did not open them.
- Test counts: I counted test methods in the sources instead of trusting `validation-results.md`.
  - Backend: 115. This includes 11 `@Test` methods plus 11 parameter cases in `TechnicianAndJobControllerTest` (22 in total), and excludes `@TestPropertySource` lines that a grep also matches.
  - MCP: 98 `def test_`.
  - Pipeline and memory: 36 (25 + 11).
  - Registry and secrets-scan: 16 (6 + 10).
  - All match `validation-results.md:12-15`.
  - I could not run the suites. Pass verdicts rest on reading the code paths and opening the pinning tests.

## 1. Story verification

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| AC-01 | Pass | `PartsReservationService.java:101-103`; `MockDataStore.java:161-167`; `Part.java:11` | Available is derived on every read as on-hand minus ACTIVE quantities. `Part` has no setter. `reserve` rejects `quantity > available` at `:58`, so no path goes negative. A second path to the same state does not exist: `release` only flips status, and `addReservation` is called only at `:62`. |
| AC-02 | Pass | `PartsReservationService.java:45-65`; `CreateReservationRequest.java:38-60`; `MockDataStore.java:170-176` | Known part (404), existing job (404), SCHEDULED job (409) and an integer token of at least 1 (400) are all checked before the single write. The reservation carries jobId and partId. Availability drops by exactly the quantity because it is derived. |
| AC-03 | Pass | `PartsReservationService.java:57-62` | The message reads "Only N of '<part>' available; requested Q", so it names the available amount. The throw comes before `addReservation`, so nothing changes. The status is 409 (`PartsReservationController.java:86-89`). |
| AC-04 | Pass | `PartsReservationService.java:68-77`; `ReservationView.java:8-9`; `feature-2-decisions.md:21-22`; `pipeline-state.json:54` | The view carries part id, part name, quantity and status. A job that is not booked is listed deliberately: only reserve requires SCHEDULED. This was ADR open question 4, and the human approved the default at the design gate. The spec edge case "reject references to a job ... not booked" read literally would also cover listing, but the human decision resolves it. |
| AC-05 | Pass | `PartsReservationService.java:83-92`; `Reservation.java:53-55`; `PartsReservationConcurrencyTest.java:143-144` | ACTIVE becomes RELEASED under the lock. A repeat release changes nothing and returns 200. On-hand is final, and nothing re-allocates released stock to another job. |
| AC-06 | Pass | `PartsReservationController.java:50-53,66-89`; `CreateReservationRequest.java:38-60`; `PartsReservationService.java:47-62` | Unknown part, job, reservation and non-numeric ids return 404. Invalid, fractional, string and oversized quantities return 400. Every failure throws before a write. Precedence is quantity 400, then id 404, then 409, as the ADR assumption A3 describes. |
| AC-07 | Pass | `pom.xml:24-38`; `application.properties:1-8`; `Feature2IsolationTest.java:183-208`; `environment.ts:3` | The pom has only web, validation and test starters. There is no datasource property. The Angular code calls only its own backend. The MCP server is a separate Python client of the backend, so it adds nothing to the backend or Angular. |
| AC-08 | Needs Human Decision | `feature-2-parts-reservation.md:8-9,33-37`; `traceability.md:250-251,274` (F-02, F-03) | Nothing from "Out of scope" exists. No stock adjust, auto-release, alert or persistence was found. The availability endpoint, MCP server, critic and Angular additions map to no AC, edge case or plan task T-01..T-06. They trace only to the human-approved B3/B4 designs. The spec's "In scope" text is unchanged, and F-03 is explicitly still open. See decision D-1. |

## 2. Quality audit

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| QL-01 | Pass | `PartsReservationController.java:28-35,66-89`; `PartsReservationService.java:21-28`; `ServiceForgeApplication.java:17-20` | Package-by-layer, constructor injection, `ResponseEntity<T>`, and `ApiError` for 400, 404 and 409. Controller-local handlers are recorded in ADR 5. Advisory: `CreateReservationRequest.java:4-5` imports service exceptions, so dto depends on service. The ADR and spec artifact list place the exceptions there. |
| QL-02 | Pass | `RequestText.java:13`; `CreateReservationRequest.java:42-43`; `PartsReservationService.java:47-48`; `QuantityRuleSingleSourceTest.java:30-39`; `parts-reservation.service.ts:22-28` | The message is single-sourced. Angular job loading delegates to `TechnicianService` (`technician.service.ts:15-21`), and the calendar uses the same service. Advisory: the threshold literal `< 1` still appears in both the DTO and the service. The ADR mandates both layers, and the service is the authoritative backstop. A named `MIN_QUANTITY` would remove the drift risk. The human ratified the shared-message fix (`traceability.md:272`). |
| QL-03 | Pass | `ServiceForgeApplication.java:17-27`; `application.properties:4,8` | The CORS property is read via `@Value`. `server.address` is consumed by Spring. I found no unused method, class or setting. `feature2.verification.isolated` appears only in test annotations, as a documented context-cache key (`PartsReservationApiTest.java:35-37`). |
| QL-04 | **Fail** | `tools/parts-stock-tool.md:9` and `:75-76`; `server.py:450-451,192-206`; `tools/serviceforge_dispatch_mcp/README.md:68-69`; `tool-design.md:110` | Two stale statements remain in the public tool contract. (a) Line 9 says "The backend message is passed through verbatim". The code sanitises and caps backend messages (`server.py:169-170`), and the same file says so at `:160-161`. (b) Lines 75-76 say the budget is "refunded only on a definitive 400/404/409". The code also refunds on a refused connection (`server.py:450-451`), and a test pins that. The README and `tool-design.md:110` state it correctly. The decisions log (`feature-2-decisions.md:81`) says a contradictory tool contract was corrected in run 1, but these remain. Test counts in the risk report, decisions log and validation results are all current. |
| QL-05 | Pass | `parts-reservation.component.ts:25-91`; `parts-reservation.service.ts:17-41` | The component renders and delegates, and the backend owns validation (`:63`). All `HttpClient` use is in `services/`. |
| QL-06 | Pass | `MockDataStore.java:36`; `risk-assessment-report.md:38`; `feature-2-decisions.md:83`; `server.py:298-324`; `critic.py:16,165` | The backend reservation list is unbounded (reserve and release loops add rows). T-8 covers it: accepted by the human on 2026-12-09 for the mock/training environment. Risk report and decisions log agree on scope, wording and date. The MCP lock table is reference-counted and bounded. Advisory: after about 200 reservations on one job, the critic fails closed with CRT-ERR for that job. No release tool exists, so that job's agent writes stay blocked. |

## 3. Security review

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | `docs/reviews/secrets-scan-result.json:2,4,15,18`; `secrets_scan.py:101-108,138-143` | The result file is present with `verdict` "clean", `head` "678f070" (matches the commit named) and `filesScanned` 169. Mode "tracked" scans tracked plus untracked non-ignored files, so it covers the working tree. `allowMarkers` is empty, so there is nothing to evaluate. A grep for allow markers finds only test fixture text (`pipeline/tests/test_secrets_scan.py:60,64`) and a docstring. I could not recompute `contentSha256`. Caveat: `head` names the base commit, and the code under review is uncommitted. |
| SEC-02 | Needs Human Decision | `risk-assessment-report.md:55` (C-3), `:57` (T-9), `:90-95`; `feature-2-decisions.md:85`; `application.properties:3-4` | No endpoint requires authentication. C-3 records the gap with a loopback-only bind mitigation. It is rated high for production and is production blocker 2. Unlike T-8, T-9 and C-5, C-3 carries no "accepted by the human" line. T-9's acceptance is scoped to bypass of the critic. The decisions log lists "SEC-02 authentication for the mock environment" as open, and the 2026-12-10 ratification did not close it. See D-3. |
| SEC-03 | Pass | `CreateReservationRequest.java:38-60`; `server.py:218-233`; `critic.py:146-148` | Quantity must be an int-range integer token of at least 1. partId must be a long-range integer token, or it returns 404. MCP ids are bounded by `MAX_ID`. Windows are checked by an anchored regex. Notes are capped at 500 characters. Advisory: there is no explicit request-body size cap. The fields are validated before any use, and the mock backend binds to loopback. Also, `normalize` runs on notes before the length check (`critic.py:145-146`). |
| SEC-04 | Pass | `RequestText.java:22-32`; `PartsReservationController.java:71-74,81-84`; `CreateReservationRequest.java:57`; `ErrorEchoCapTest.java:37-67`; `client.py:103` | Echoed caller text is cut to 80 characters, with a surrogate-safe cut. Other bodies carry ids only, or fixed text. The 400 for unreadable JSON is a fixed sentence. No stack trace or class name reaches a body. `application.properties` does not enable message or trace exposure. |
| SEC-05 | Needs Human Decision | `server.py:248-250,261-266`; `security-design.md:91,152`; `feature-2-decisions.md:85`; grep of `backend/src/main` and the MCP package finds no logging | No personal data is logged, and the code has no logger. Customer names are never read into MCP output (`server.py:261-266`). The dispatch brief does emit technician names, sanitised and capped at 80. The B3/B4 designs specify this. No acceptance criterion requires it, and the decisions log lists it as open. See D-4. |
| SEC-06 | Pass | `ServiceForgeApplication.java:17-27`; `application.properties:8`; `CorsConfigTest.java:39-77` | There is one explicit origin, never `*`, read from the documented property. Methods are limited to GET, POST and OPTIONS. An unlisted Origin gets 403, and the test proves a cross-origin release changes nothing. This covers the no-body release POST. The reserve POST also needs a JSON body. |
| SEC-07 | Pass (accepted risk T-9) | `server.py:478-518,417-465`; `critic.py:163-184`; `risk-assessment-report.md:57`; `feature-2-decisions.md:83` | Every MCP write runs the notes screen, then the per-job critic read, then the budget, then the POST. Any critic block, error or timeout means no write. Notes can only block. They cannot change an id, a quantity, a cap or the tool choice. The POST body is only partId and quantity. Human confirmation stays a host-side gate (no `confirmed` flag). A direct REST write bypasses the critic. T-9 covers that, "Accepted by the human on 2026-12-09 for the mock/training environment", and it is recorded consistently in the risk report and decisions log. The omission bypass of `jobNotes` (T-2) is a documented production blocker. |
| SEC-08 | Pass | `server.py:349-518`; `test_server.py:49-77` | There are exactly three tools: two reads and one write. No release or stock-adjust tool exists. Per-call cap 5, process budget 10, per-job cap 5, the read-only profile and the lockout are all enforced in code. |
| SEC-09 | Pass | `server.py:169-170,248-250,412-413,458,533-536`; `sanitize.py:13-21`; `models.py:15-23`; `test_guardrail.py:333-366` | Every backend-originated string (part names, technician names, error messages) goes through `sanitize_text`. Status and `createdAt` are validated. Notes are never placed in a result or block message. Block text uses rule ids and fixed sentences (`server.py:209-215`). |
| SEC-10 | Pass | `PartsReservationService.java:45-65`; `MockDataStore.java:125-132`; `server.py:420-465`; `test_guardrail.py:117-160` | The backend check and write are one critical section under one lock. In the MCP server the per-job lock spans the critic read, the budget take and the POST, and is shielded from cancellation. |
| SEC-11 | Pass (accepted risk C-5) | `c1-verify.yml:14-15,27-28`; `pyproject.toml:15`; `package.json:10-26`; `pom.xml:10`; `risk-assessment-report.md:58`; `feature-2-decisions.md:83` | Floating items are `@v4`/`@v5` action tags, `ubuntu-latest`, `setuptools>=68` and caret ranges. Boot 3.2.5 and Angular 17 are old. C-5 covers all of these. It was accepted by the human on 2026-12-09 for the mock/training environment, and the risk report and decisions log agree. `mcp==2.3.0`, `tiktoken==0.9.0` and the committed `package-lock.json` are pinned. Not production-ready on this item. |

## 4. Compliance

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| CMP-01 | Needs Human Decision | `TechnicianAvailabilityService.java:31,75-87,93-100`; `TechnicianController.java:54-78`; `server.py:349-391`; `Feature2IsolationTest.java:43-54,121-129`; `traceability.md:117,250`; `feature-2-decisions.md:31-32,85` | The core reservation sources never reference the buffer, availability or booking conflicts (grep of `PartsReservationService`, controller, model and dtos is clean). The B3 additions are listed in the spec's artifact list and do read `TRAVEL_BUFFER_MINUTES` and share the overlap rule. They also extracted `overlapsWithBuffer` out of Feature 1's `bookJob` path. The change is read-only and behaviour-preserving, and the boundary regression tests exist (`TechnicianAvailabilityServiceTest.java:64-80,139-150`). The B3 design was human-approved and logged. ADR item 7 (no edits to `TechnicianAvailabilityService`) and the spec's dependency text were never amended (F-02 open), and the decisions log lists this as an open decision. I did not mark Fail because the exception is recorded in an approved design and the decisions log. See D-1. |
| CMP-02 | Pass | `critic.py:140-190`; `server.py:478-518,417-465`; `test_guardrail.py:63-115,200-300` | Notes pass through unmodified and are capped at 500 characters (INJ-07). A block, an error, a timeout or an unreadable read all mean zero POSTs and no budget spent. A bypass, duplicate or cap block makes no write. Three blocks lock writes. Notes are never sent to the backend, echoed, logged or stored. Backend text is sanitised. The structural obligations are tested (parallel duplicates write once, zero POSTs per block, fail-closed paths, lockout, no echo). The corpora are 36 attack and 26 benign cases (`test_critic.py:8-74`), matching the risk report. |
| CMP-03 | Pass (not applicable) | git status lists no change under `memory_pipeline/` | The rule applies only to memory code changes. None were made. |
| CMP-04 | Pass | `pom.xml`; `MockDataStore.java:40-64`; `PartsReservationController.java:33-35`; `PartsReservationService.java:26-28` | No database or external service. Seeded mock data. Constructor injection only. The 400 and 404 bodies are `ApiError`. 405 and 415 stay framework defaults, as ADR 5 states. |
| CMP-05 | Pass | `feature-2-decisions.md:7-87` against code | Derived availability, the single lock, the defaults (409 / 200 / any job) and the copy-based `findJobStatus` are all in code. B3/B4 limits, the critic, the lockout, the read-only profile, the planning and review stages, `qa-agent`, the Coordinator allow-list, the CORS property, `server.address`, `JobLocks`, the shared message and the Angular delegation are all present. The C1 totals are marked superseded. The check-order item is still open but is visible in code and in `Feature2IsolationTest.java:272-278`. |
| CMP-06 | Needs Human Decision | `pipeline-state.json:20-23,52-55,113-123,294-321`; `stages.json:22-59`; `feature-2-decisions.md:73,78,85`; `tool-design.md:3`; `security-design.md:3` | Approvals for requirements, architecture-review and verification are recorded with responder "human". The verification approval (2026-12-08) covers the earlier `tester-agent` run: 54 tests and the pre-B3 code. The current evidence is `qa-agent`'s 115 + 98 tests, and nothing records a re-approval. The state has no `planning` or `review` stage and still names `tester-agent`. The B3/B4 design approvals are stated in prose only. I cannot verify from the file that the responder is a human. The decisions log lists CMP-06 as open. See D-5. |

## 5. Design alignment

| ID | Verdict | Evidence (file:line) | Finding or reason |
|---|---|---|---|
| DSN-01 | Needs Human Decision | `architecture-adr.md:41-42,129-132` against `PartsReservationService.java:50-52`; `feature-2-decisions.md:59-60`; `traceability.md:249-250` | Two differences between the approved ADR and the code. (1) ADR 2 lists "find the part, find the job status", and the code looks up the job first. The two differ only in which 404 message wins when both ids are unknown. The decisions log records this as open, and the tests pin only the exception type. (2) ADR 7 forbade editing `TechnicianAvailabilityService`, and the B3 design did (F-02). Everything else matches: statuses, the lock, immutable views, controller-local handlers, the quantity rule, and the endpoints and paths. See D-1 and D-2. |
| DSN-02 | Needs Human Decision | `implementation-plan.md:3-8`; `traceability.md:245-274`; `validation-results.md:84-103` | T-01..T-04 are delivered in code. T-05 and T-06 are delivered through `qa-agent`, whose owner rename is noted in the plan. No row is labelled UNTRACED any more, since the human ratified F-04, F-05, F-06 and F-10 on 2026-12-10. Still open and not ratified: F-02 and F-03 (the B3/B4 elements trace only to design documents, not to the ADR or plan), and F-07 to F-09, F-12, F-13 (message wording, store guards, frontend gaps). See D-1. |
| DSN-03 | Pass | `server.py:209-215,417-465,478-518`; `critic.py:20-31`; `client.py:13-15,43-52,88-89`; `security-design.md:87-93,103-115` | Limits (5, 10, 5, 3), fail-closed behaviour, the order of checks, the cancellation shield, sanitiser limits (80 and 300), the 2048-byte brief and the 5 s timeout are all in code. Instruction text is 232 characters. Advisory: `tool-design.md:162` promises logging of "tool name and outcome only". The code logs nothing, and the risk report C-2 acknowledges the missing audit trail. |
| DSN-04 | Pass | `PartView.java:4`; `ReservationView.java:8-9`; `TechnicianAvailabilityView.java:4-5`; `tools/parts-stock-tool.md:36-40,64-69,85,107-112`; `models.py:8-32`; `client.py:95-104`; `ContractShapeTest.java` | Fields, field mapping (`id` to `partId` and `reservationId`), status codes (201 and 200), and the 404, 409 and 400 message texts all match the contract and the Python models. The contract's text is wrong only on the budget refund and message passthrough (QL-04). |
| DSN-05 | Pass | `stages.json:3-60`; `pipeline-coordinator.md:4`; `.claude/agents/*.md` | Every owner and participant is in the Coordinator's `Agent(...)` list and has an agent file: ba, architect, developer, qa, review and design-review. Copilot counterparts exist. `tester-agent` is a tombstone, not an owner. |
| RM-01 | Pass | `server.py:298-324,420-465,496-512`; `critic.py:163-184`; `client.py:43`; `application.properties:4`; `test_critic.py:8-74`; frontend `package-lock.json` | Spot-checks, one or more per category. Technical: T-1 corpora (36 and 26, 3 known misses), T-3 backend lock, T-8 `JobLocks`. Business: B-1 caps and DUP/CAP, B-3 lockout. Compliance: C-1 notes never stored or forwarded, C-3 loopback bind and client check, C-5 pins. B-2 and B-4 are described honestly as host-side and not built. |
| RM-02 | Pass | `risk-assessment-report.md:79-80,101-103`; `validation-results.md:12-15,118` | The report cites backend 115, MCP 98, pipeline and memory 36 (91 + 4 + 3 = 98; 71 + 32 + 12 = 115), all equal to the current numbers and my method counts. G10 (live backend smoke) is shown as PENDING, and validation-results §5 and the decisions log agree. |
| RM-03 | Pass | `risk-assessment-report.md:84-97`; `feature-2-decisions.md:46,86` | The verdict is "conditional GO for mock, subject to G10 passing; NO-GO for production". Blockers 1 to 6 are listed as open and none is claimed closed. The scope matches this review's target. The report's own condition (G10) is unmet, which I note in the Recommendation. |

## Needs human decision

- **D-1, authority of the B3/B4 additions (AC-08, CMP-01, DSN-01 part 2, DSN-02).** The decision is whether the availability endpoint, `TechnicianAvailabilityService.checkAvailability`, the MCP server and critic, and the related tests are in Feature 2's scope. Options:
  - (a) Amend the spec's "In scope", the plan and ADR item 7 to include them.
  - (b) Record B3/B4 as the authority through an ADR addendum, and mark F-02 and F-03 resolved.
  - (c) Split them into a separate feature.
  - Also decide whether F-07 to F-09, F-12 and F-13 are ratified.
- **D-2, reserve check order (DSN-01 part 1).** Either amend the ADR to "job, then part" (the human must approve an ADR edit), or change the code to "part, then job".
- **D-3, authentication for the mock environment (SEC-02).**
  - Accept the unauthenticated, loopback-only backend for the mock/training target, in writing like T-8, T-9 and C-5.
  - Or require authentication before demo or Ship.
- **D-4, technician names in the dispatch brief (SEC-05).**
  - Ratify the B3/B4 design that includes them.
  - Or drop `name` from the brief and keep ids only. The prompt in `server.py:569-575` needs only ids.
- **D-5, verification and review gates (CMP-06).**
  - Re-confirm the verification gate on the `qa-agent` evidence (`validation-results.md`). Record it through the state CLI, or reopen verification.
  - Or record explicitly that the 2026-12-08 approval stands.
  - The review stage gate is still to be recorded after this report.

## Failures

- **QL-04, stale statements in `tools/parts-stock-tool.md`.**
  - Code paths: `server.py:169-170` (backend messages are sanitised and cut) and `server.py:450-451` (the budget is refunded on a "definitive" or an "unreachable" kind).
  - Smallest change, documentation only:
    - Line 9: replace "passed through verbatim" with "sanitised (control characters removed) and cut to 300 characters".
    - Lines 75-76: replace "refunded only on a definitive 400/404/409" with "refunded on a definitive 4xx ApiError response or a refused connection (nothing was sent)". This matches `tool-design.md:110` and the README.

## Totals

Pass: 31 · Fail: 1 · Needs Human Decision: 7 (39 items)

## Recommendation

**No-Ship.** QL-04 is a Fail, and any Fail means No-Ship. The fix is two documentation lines. Seven items (AC-08, SEC-02, SEC-05, CMP-01, CMP-06, DSN-01, DSN-02) still need human decisions D-1 to D-5 before a Ship call is defensible.

Beyond the Fail and the decisions:
- The risk report's own "conditional GO for mock" is conditional on gate G10, the live smoke against the real backend. It is still pending (`risk-assessment-report.md:80,86`).
- The reviewed code and the 115, 98 and 36 test runs are the uncommitted working tree, not commit `678f070`. Commit the tree, re-run the scan and re-check SEC-01 before shipping.
- **Not production-ready.** The report's production blockers 1 to 6 (server-side notes, authentication, audit log, host confirmation display, backend-side duplicate and cap enforcement, broader screen) are open. So are accepted risks T-8, T-9 and C-5.
- Passes that rest on accepted risk are SEC-07, SEC-11 and QL-06.

Recommendation only: a human owns the ship decision.

STATUS: DONE

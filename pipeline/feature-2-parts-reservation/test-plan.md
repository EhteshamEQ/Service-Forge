# Test plan — Feature 2 Parts Reservation (Session C1, Kata 2)

**Source of truth for criteria:** `pipeline/features/feature-2-parts-reservation.md` (our `requirements.md`; no Jira, per the home task). **Code under test:** `backend/src/main/java/com/serviceforge/`
(`PartsReservationService`, `PartsReservationController`, `MockDataStore`, `Part`, `Reservation`, `ReservationStatus`, `dto/PartView`, `dto/ReservationView`, `dto/CreateReservationRequest`, the three exceptions) and the
guarded write in `tools/serviceforge_dispatch_mcp/` (`critic.py`, `server.py`). Rule: `pipeline/rules/job-notes-injection-guardrail.md`. Contract: `tools/parts-stock-tool.md`.

**How to read it:** `Status` is either an existing test (by method name, class abbreviations below) or **NEW** (to be written by `qa-agent`). Only gaps become NEW tests: fewer, traceable tests beat many trivial ones
(the Green-Checkmark Trap). Est. is S (under 10 min), M (about 20), L (about 40).
`Api` = `controller/PartsReservationApiTest`, `Conc` = `controller/PartsReservationConcurrencyTest`, `Smoke` = `controller/PartsReservationSmokeTest`, `Views` = `service/PartsReservationViewsTest`,
`FindStatus` = `data/MockDataStoreFindJobStatusTest`, `Guard` = `tools/.../tests/test_guardrail.py`, `Critic` = `tests/test_critic.py`.

## Test cases

| AC / Ref | Test case | Category | Priority | Est. | Dependencies / Mocks | Status |
|---|---|---|---|---|---|---|
| AC-1 | Available = on hand minus ACTIVE reservations, on hand never changes, never negative | Correctness | High | S | Seeded `MockDataStore` (real, in memory) | Api `ac1_availableIsOnHandMinusActive...`, `ac1_availabilityNeverNegative...` |
| AC-1 | Same, at service level with no Spring context | Correctness | High | M | `new MockDataStore()` + seed; no mocks | **NEW** `PartsReservationServiceUnitTest` |
| AC-2 | Reserve a booked job: ACTIVE reservation linked to part and job, availability drops by exactly qty | Correctness | High | S | Seeded job 1 (SCHEDULED) | Api `ac2_reserveCreatesActive...`, `ac2_reserveWorksForJobBookedThroughFeature1Endpoint`; Smoke round trip; **NEW** unit-level twin |
| AC-3 / EC-2 | Over available by one: conflict, no reservation, no inventory change | Correctness | High | S | Part 4 (1 unit) | Api `ac3_overByOneIsConflictAndChangesNothing`; **NEW** unit-level twin |
| AC-3 | 50 threads race for the last unit: exactly one succeeds, rest conflict, no 500 | Concurrency | High | M | Thread pool; real store | Conc `ac1_ac3_fiftyThreadsRaceForTheLastUnit...`; **NEW** unit-level race (no HTTP) |
| EC-3 | Reserve exactly the full availability leaves 0 | Correctness | Medium | S | Part 4 | Api `edge_fullAvailabilityReserveIsAcceptedAndLeavesZero`; **NEW** unit-level twin |
| AC-4 | List a job's reservations with part, quantity, status | Correctness | Medium | S | A reservation created in setup | Api `ac4_jobReservationsListShowsPartQuantityAndStatus`; Smoke |
| AC-5 / EC-5 | Release flips ACTIVE to RELEASED and restores exactly once; repeat release changes nothing | Correctness | High | S | One reservation | Api `ac5_releaseMarksReleasedAndRestoresQuantityExactlyOnce`, `ac5_repeatReleaseIs200...`; Conc 50-way release; **NEW** unit-level twin |
| AC-5 / EC-6 | Released stock is not transferred to another job | Correctness | Medium | S | Two jobs | Api `ac5_releasedStockIsNotTransferredToAnotherJob` |
| AC-6 / EC-1 | Invalid quantity (0, negative, fractional, missing, null, huge) is 400 and changes nothing | Contract | High | M | 16 request bodies | Api `ac6_invalidQuantitiesAre400AndChangeNothing`; **NEW** service-level invalid quantity |
| AC-6 / EC-7 | Unknown part, job or reservation id is 404 and alters nothing else | Contract | High | S | State snapshot compare | Api `ac6_unknownPartJobAndReservationAre404...`, `ac6_unmatchedOrMistypedBodyPartIdIs404...`, `ac6_nonNumericOrOutOfRangePathIdsAre404...`; Smoke `rejectsBadInputWithExpectedCodes` |
| EC-4 | Job not booked is 409 and changes nothing; null job slot or status reads as not found | Correctness | High | S | Job cancelled through `Job.setStatus` in test code | Api `edge_reserveForJobThatIsNotBookedIs409...`, `edge_jobWithNullStatusIsTreatedAsNotFoundNever500`; FindStatus (4) |
| EC-8 | Cancelling a job does not release its reservations; list and release still work | Correctness | Medium | S | `Job.setStatus` | Api `edge_jobCancellationDoesNotReleaseAndListAndReleaseStillWork` (cancel half). **Schedule-change half: not testable, no reschedule endpoint exists** |
| AC-6 (ordering) | Check precedence: invalid quantity (400) beats unknown ids (404), which beat job-not-booked (409), which beats insufficient stock (409). Both-unknown asserts only "404" (ADR/code differ on which message; recorded in ADR Addendum A1) | Contract | Medium | M | Seeded store, cancelled job | **NEW** `Feature2IsolationTest` |
| AC-7 | No database or external service: no JDBC/JPA/Mongo/Redis/H2 dependency in `pom.xml`, no `spring.datasource` property, no HTTP client use in Feature 2 sources; data seeded in memory | Correctness | High | M | Reads `pom.xml`, `application.properties`, sources | **NEW** `Feature2IsolationTest` (today only checked by hand in `verification-report.md`) |
| AC-7 | Seeded parts and reservations present at startup | Correctness | Low | S | Spring context | Api `ac7_seededInMemoryStateIsAvailableAtStartup` |
| Dependency (Feature 1) | **Correctness:** Feature 2 code never reads the 45-minute buffer: no `TRAVEL_BUFFER`, `TechnicianAvailabilityService` or `bufferMinutes` in any Feature 2 source; `PartsReservationService` has no such field or constructor parameter | Correctness | High | M | Source scan + reflection | **NEW** `Feature2IsolationTest` |
| Dependency (Feature 1) | Technician availability for the same window is identical before and after reserve and release | Correctness | High | M | `TechnicianAvailabilityService.checkAvailability` on the same store | **NEW** `Feature2IsolationTest` |
| Dependency (Feature 1) | Existing buffer boundary tests still pass unchanged | Regression | High | S | None | `TechnicianAvailabilityServiceTest` (18), `TechnicianAndJobControllerTest` |
| Contract (Java to Python) | JSON the MCP client consumes: `PartView` {id, name, onHand, available}; `ReservationView` {id, jobId, partId, partName, quantity, status, createdAt} with `createdAt` as an ISO local date-time string; `ApiError` {message}; `TechnicianAvailabilityView` fields | Contract | High | M | Jackson `ObjectMapper` (no Spring) | **NEW** `ContractShapeTest` |
| Views | Service returns immutable views, never live `Part` or `Reservation` | Correctness | Medium | S | None | Views (3) |
| Tool contract | `get_part_stock` and `reserve_part_for_job` error cases (400, 404, 409), over-limit, timeout, backend down | Contract | High | M | `StubBackend` | `test_server.py` `ReserveTests`, `PartStockTests`; `test_client.py` |
| Security / bypass | Injection note is blocked with zero POSTs and budget intact; attack corpus 36/36 blocked; benign 0/26 blocked; known misses documented | Security | **Highest** | S | `StubBackend`, real `critic.py` | Guard `NotesPathTests`, Critic corpora |
| Security / bypass | **Against the finished flow:** the same injection note sent at the end of a real chain is blocked and a clean reserve afterwards still succeeds | Security | **Highest** | M | `StubBackend` with state | **NEW** `test_integration_flow.py` |
| Integration | Chain: `get_technician_availability` then `get_part_stock` then `reserve_part_for_job` (critic approves, reads before the write) then stock reflects the reservation; in process, no live server | Integration | High | L | `StubBackend` routes for availability, part and job reservations | **NEW** `test_integration_flow.py` |
| Integration | Chain with a failing critic read (backend 500) is blocked and writes nothing | Integration | Medium | S | `StubBackend` | **NEW** `test_integration_flow.py` |
| Integration (Java) | Book job through the Feature 1 endpoint, then reserve, then list | Integration | Medium | S | Spring context | Api `ac2_reserveWorksForJobBookedThroughFeature1Endpoint` |
| Guardrail | Duplicate and per-job cap blocked under a lock; lockout; read-only; fail closed | Security | High | M | `StubBackend` | Guard `ConcurrencyTests`, `FailClosedTests`, `LockoutAndScopeTests` |

## Planned new tests (8 to 10 per file, all traceable)

- **Java** (`backend/src/test/java/com/serviceforge/...`): `service/PartsReservationServiceUnitTest` (pure JUnit; AC-1..6, EC-3/4/7/8, a thread race), `service/Feature2IsolationTest` (45-minute rule, AC-7, check precedence),
  `dto/ContractShapeTest` (JSON field names and types).
- **Python** (`tools/serviceforge_dispatch_mcp/tests/test_integration_flow.py`): chained flow, injection block at the end of the chain, failing critic read.

## Prioritization

1. Guardrail bypass against the finished flow and the AC-critical reserve/refuse logic (AC-2, AC-3, AC-5, AC-6).
2. Feature 1 isolation (45-minute rule, buffer unchanged) and the Java-to-Python contract.
3. AC-7 and check-order precedence. 4. Cosmetic edges (seed data present, list order).

## Out of reach, documented not hidden

- **Stock-lookup timeout and mid-reservation rollback** (generic task text): the Java service has no external stock lookup and one atomic append under a lock, so there is nothing to time out or roll back. Failure atomicity is
  tested instead ("every failure leaves state unchanged"); client timeouts are tested in `test_client.py` and the critic deadline in `Guard`.
- **EC-8 schedule change:** no reschedule endpoint exists, so only the cancellation half is testable.
- **Feature 1 overlap bug:** the generic task calls it an open risk. It was **fixed in A2** (half-open intervals with the 45-minute buffer) and is covered by `TechnicianAvailabilityServiceTest`; it is no longer a risk to Feature 2.
- **Known bypass:** an agent that omits `jobNotes` skips the notes screen (`notesScreened:false`); the structural checks still apply. Production blocker in `risk-assessment-report.md` (T-2).
- **Frontend:** no test runner exists (`npm run build` only), so the Angular screen is verified by build only.
- **Live backend:** the critic was run against the real Spring backend on 2026-12-10 (gate G10 passed; see `tools/serviceforge_dispatch_mcp/live_smoke.py`), but the tests listed here still use the stub; every integration test here uses the in-process stub.

## Build status

All rows marked **NEW** were built by `qa-agent` (two runs, see `qa-run-transcript.md`): `PartsReservationServiceUnitTest` (11), `Feature2IsolationTest` (13), `ContractShapeTest` (8), `test_integration_flow.py` (4). Results and the
criterion-to-test table are in `validation-results.md`; the optimization evidence is in `optimization-report.md`.

## Time log (estimated vs actual)

| Task | Estimated | Actual | Notes |
|---|---|---|---|
| Kata 1: measure and write the optimization report | about 30 min (live session) | about 17 min | See `ai-use-log.md` |
| Part A: this test plan | ~15 min | about 3 min | Most rows were mapping existing tests |
| Part B: qa-agent, tests, run, capture | ~35 min | about 17 min | Two agent runs plus independent verification |
| Write-up and pipeline wiring | ~10 min | about 6 min | CI workflow, stages.json, docs |

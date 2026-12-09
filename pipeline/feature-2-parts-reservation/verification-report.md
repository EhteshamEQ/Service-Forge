# Feature 2 Parts Reservation - Verification Report (T-05 / T-06)

Spec: `pipeline/features/feature-2-parts-reservation.md`. Design: `pipeline/feature-2-parts-reservation/architecture-adr.md` ("Required tests" and the five human-accepted defaults). No production code was modified by the tester. Nothing committed.

> **Historical snapshot (T-05 / T-06 run).** The counts below were true when this report was written and are not kept current. The current evidence is `validation-results.md` (Session C1 onward); the review standard checks that file, not this one.

## Result: PASS, no failures

| Command | Result |
|---|---|
| `mvn -f backend/pom.xml clean test` | 54 run, 0 failures, 0 errors, 0 skipped. BUILD SUCCESS |
| `npm run build` (frontend) | Succeeded (main.js 2.36 MB). Frontend has no test runner (no `test` script in package.json), so UI behaviour is not automatically verified; only compilation/bundling is. |

Per class: PartsReservationApiTest 20, PartsReservationConcurrencyTest 2, PartsReservationSmokeTest 2 (developer), PartsReservationViewsTest 3, MockDataStoreFindJobStatusTest 4, TechnicianAndJobControllerTest 12 + TechnicianAvailabilityServiceTest 11 = 23 Feature 1 tests, unchanged files, all pass.

Stability: the concurrency class was re-run 5 more times with no failure. Non-vacuity: on a scratch copy outside the repo, the store lock was removed; the last-unit race test then failed (round 1: five 201s instead of one), so the test does detect an oversell. The scratch copy was deleted.

## Test files (all new, in working tree)
- `backend/src/test/java/com/serviceforge/controller/PartsReservationApiTest.java`
- `backend/src/test/java/com/serviceforge/controller/PartsReservationConcurrencyTest.java`
- `backend/src/test/java/com/serviceforge/service/PartsReservationViewsTest.java`
- `backend/src/test/java/com/serviceforge/data/MockDataStoreFindJobStatusTest.java`

The API and concurrency classes use a test-only property plus `@DirtiesContext(AFTER_EACH_TEST_METHOD)`: each test starts from seed state and the developer's smoke test context (which assumes reservation id 1) is never polluted.

## DoD / AC traceability

| Item | Covering tests | Result |
|---|---|---|
| AC1 available = on-hand minus active; never negative | ApiTest `ac1_availableIsOnHandMinusActiveReservationsAndOnHandNeverChanges`, `ac1_availabilityNeverNegativeEvenWhenOverRequested`; Concurrency race test (available 0 after 50 threads) | PASS |
| AC2 reserve creates ACTIVE reservation linked to part and job, reduces by exactly the amount | `ac2_reserveCreatesActiveReservation...`, `ac2_reserveWorksForJobBookedThroughFeature1Endpoint`, `edge_fullAvailabilityReserveIsAcceptedAndLeavesZero`, `ac6_validIntegerQuantityOneSucceeds` | PASS |
| AC3 over-request is a clear 409, no reservation or inventory change | `ac3_overByOneIsConflictAndChangesNothing`; Concurrency last-unit race (exactly one 201, 49 x 409, one ACTIVE, 10 rounds, with 20 concurrent `bookJob` threads whose exceptions are caught and discarded) | PASS |
| AC4 list a job's reservations with part, quantity, status | `ac4_jobReservationsListShowsPartQuantityAndStatus` | PASS |
| AC5 release marks RELEASED, restores exactly once, no transfer; repeat release does not restore again | `ac5_releaseMarksReleasedAndRestoresQuantityExactlyOnce`, `ac5_repeatReleaseIs200AndDoesNotRestoreAgain`, `ac5_releasedStockIsNotTransferredToAnotherJob`, Concurrency `ac5_fiftyConcurrentReleases...` (50 x 200 RELEASED, restored once) | PASS |
| AC6 unknown part/job/reservation = 404; invalid quantity = 400; failures change nothing | `ac6_invalidQuantitiesAre400AndChangeNothing` (16 bodies: `"2"`, 1.0, 1e0, 1.5, null, missing, 0, -1, 2147483648, true, array, object, malformed JSON, empty body, missing/null partId), `ac6_unmatchedOrMistypedBodyPartIdIs404...` (99, "abc", "7", 1.5, out-of-long), `ac6_unknownPartJobAndReservationAre404...`, `ac6_nonNumericOrOutOfRangePathIdsAre404...` | PASS |
| AC7 in-memory, seeded at startup, no DB/external service | `ac7_seededInMemoryStateIsAvailableAtStartup`; manual check: `backend/pom.xml` unmodified (git diff empty) and grep finds no jdbc/jpa/h2/mongo/redis/datasource | PASS |
| Edge: job exists but not booked | `edge_reserveForJobThatIsNotBookedIs409...` (CANCELLED and COMPLETED set via `Job.setStatus` in test code) | PASS |
| Edge: cancel does not release (list/release still allowed per accepted default) | `edge_jobCancellationDoesNotReleaseAndListAndReleaseStillWork` | PASS |
| Edge: null job status is 404, not 500 | `edge_jobWithNullStatusIsTreatedAsNotFoundNever500`; `MockDataStoreFindJobStatusTest` (null slot, null status, null id, live store with null slot) | PASS |
| ADR: no live Part/Reservation returned | `PartsReservationViewsTest` (return types, unmodifiable lists, earlier views not mutated) | PASS |
| ADR: Feature 1 `@Valid` body on `POST /api/jobs` unchanged; Feature 2 handlers do not leak | `feature1_validFailureOnPostJobsKeepsItsExistingBodyAndIsNotShapedByFeature2Handlers` | PASS |
| Feature 1 context: 45-minute buffer, 23 existing tests | `TechnicianAvailabilityServiceTest` (11) + `TechnicianAndJobControllerTest` (12), files unmodified | PASS |

## Caveats and items not automatically verifiable
- Frontend: build only; no UI test runner exists, so the Angular parts-reservation screen is not behaviourally verified.
- Spec edge case "schedule change does not release reservations": no reschedule endpoint exists, so only cancellation (via `Job.setStatus`) is tested.
- The Feature 1 `@Valid` "existing body" baseline is the framework default (no `@ControllerAdvice` exists in the repo); in MockMvc this is an empty body, and the test asserts that. Not compared against a pre-Feature-2 build.
- The spec does not state status codes for not-booked (409), repeat release (200) or list/release for non-booked jobs; the tests encode the human-accepted ADR defaults, not spec wording. Duplicate-submission behaviour (accepted as-is) is intentionally untested.
- The findJobStatus null-slot-in-live-list case uses reflection on `MockDataStore.jobs` (test-only), so it would need updating if that field is renamed.
- The 404 on a mistyped body `partId` versus 400 on a missing one is an ADR decision (spec only says unknown ids are 404 and invalid quantities are validation errors); tests assert the ADR rule.
- Race tests rely on timing; they passed in every run (1 full suite plus 5 repeats), and the mutation check shows they fail without the lock.

# Feature 2 — Parts Reservation

| Field | Value |
|---|---|
| **Status** | Built and verified (Session C1); independently reviewed (Session C2, `docs/reviews/`); human decisions recorded 2026-12-10 |
| **One-line intent** | Let dispatchers reserve available parts inventory for booked jobs and release reservations when plans change. |
| **Depends on** | Feature 1 decision: **standard travel buffer per job is 45 minutes** (`pipeline/decisions/feature-1-decisions.md`). Reservations attach to Feature 1's booked jobs; this feature does not alter their scheduling or travel-buffer rules. |
| **In scope** | Maintain seeded, in-memory part quantities; calculate available stock after active reservations; reserve a positive whole-number quantity of one known part for an existing booked job; list a job's reservations; and release a reservation. Added by human decision on 2026-12-10 (AC-08): the dispatcher MCP server with its three tools, the reservation critic and the technician-availability endpoint built in Sessions B3 and B4, as specified in `tool-design.md` and `security-design.md`; they add no acceptance criterion. |
| **Out of scope** | Purchasing, receiving or adjusting stock; supplier or warehouse management; low-stock alerts; automatic reservation release or transfer when a job is cancelled, rescheduled, or no longer needs a part; and persistent or external inventory systems. A dispatcher must release a reservation explicitly, then make a separate reservation to allocate that stock to another job. |
| **Definition of Done** | All acceptance criteria below pass; valid reservation and release operations update available quantities correctly; invalid and unavailable requests return clear errors without changing inventory; and automated tests cover the listed edge cases. |

## Artifacts this feature touches
Developer agent (implementation, T-01 to T-04). Paths relative to repo root.

Backend, new:
- `backend/src/main/java/com/serviceforge/model/Part.java`, `Reservation.java`, `ReservationStatus.java`
- `backend/src/main/java/com/serviceforge/dto/PartView.java`, `ReservationView.java`, `CreateReservationRequest.java`
- `backend/src/main/java/com/serviceforge/service/PartsReservationService.java`, `ResourceNotFoundException.java`, `InvalidRequestException.java`, `ReservationConflictException.java`
- `backend/src/main/java/com/serviceforge/controller/PartsReservationController.java`
- `backend/src/test/java/com/serviceforge/controller/PartsReservationSmokeTest.java` (developer smoke test only)

Backend, changed (additive only):
- `backend/src/main/java/com/serviceforge/data/MockDataStore.java` (seeded parts, reservation list/id sequence, single parts lock, read-only `findJobStatus`)

Frontend, new:
- `frontend/src/app/models/part.model.ts`
- `frontend/src/app/services/parts-reservation.service.ts`
- `frontend/src/app/parts-reservation/parts-reservation.component.ts`, `.html`, `.css`

Frontend, changed:
- `frontend/src/app/app.module.ts`, `frontend/src/app/app.component.html`

Added after the original approval (Sessions B3, B4, C1, C2; element-by-element trace in `pipeline/feature-2-parts-reservation/traceability.md`):
- `backend/src/main/java/com/serviceforge/dto/RequestText.java`, `ServiceForgeApplication.java` (CORS from a property), `backend/src/main/resources/application.properties` (CORS origin, `server.address`)
- `TechnicianController`, `TechnicianAvailabilityService`, `TechnicianAvailabilityView` (the additive availability endpoint, B3)
- `tools/serviceforge_dispatch_mcp/` (the MCP server, reservation critic and tests, B3 and B4) and `tools/parts-stock-tool.md`
- Review-fix and C1 tests under `backend/src/test/java/com/serviceforge/` (`CorsConfigTest`, `ErrorEchoCapTest`, `QuantityRuleSingleSourceTest`, `PartsReservationServiceUnitTest`, `Feature2IsolationTest`, `ContractShapeTest`)

QA agent: `pipeline/feature-2-parts-reservation/test-plan.md` (plan), `pipeline/feature-2-parts-reservation/validation-results.md` (results) and the tests listed there.

## User stories

- As a dispatcher, I want to see a part's available quantity so that I can tell whether it can be committed to a job.
- As a dispatcher, I want to reserve a part for an existing booked job so that the required part is not promised to another job.
- As a dispatcher, I want to see the reservations for a job and release a reservation when plans change so that inventory availability stays accurate.
- As a dispatcher, I want a released part to become available inventory again so that it can be reserved for another job if needed.

## Acceptance criteria

1. A part's available quantity is its on-hand quantity minus the quantities of its active reservations; it must never be negative.
2. A request to reserve a positive whole-number quantity of a known part for an existing booked job creates an active reservation linked to that part and job, and reduces the part's available quantity by exactly that amount.
3. If the requested quantity exceeds the available quantity, the request is rejected with a clear conflict error; neither a reservation nor an inventory change is made.
4. A dispatcher can retrieve the reservations associated with a booked job, including each reservation's part, quantity, and active or released status.
5. Releasing an active reservation marks it released and restores its quantity to general availability exactly once; the part remains in on-hand inventory and is not automatically transferred to another job. Repeating the release does not restore stock again.
6. Unknown part, job, or reservation identifiers return a not-found error. Invalid quantities return a validation error. Failed requests do not change inventory or reservation state.
7. Part quantities and reservations are held in the existing in-memory mock-data approach and seeded at startup; no database or external inventory service is introduced.

## Edge cases

- Reject zero, negative, fractional, or otherwise invalid quantities without changing state.
- Reject a reservation when requested quantity exactly exceeds remaining availability by even one unit.
- Permit a reservation equal to the full available quantity, leaving availability at zero.
- Reject references to a job that does not exist or is not booked.
- Releasing an already released reservation must not restore its quantity a second time.
- If a job no longer needs a reserved part, releasing the reservation makes that quantity available to any job; reserving it for another job requires a separate explicit reservation.
- Releasing or reserving against an unknown identifier must not alter any other reservation or part quantity.
- A job cancellation or schedule change does not implicitly release its reservations; the dispatcher releases them explicitly.

## Dependencies on Feature 1

- Reservations require an existing booked job and use its identifier as the association.
- The **45-minute standard travel buffer per job** from Feature 1 remains authoritative for technician scheduling. Parts reservation neither recalculates nor changes job availability, booking conflicts, or that buffer.

## Success metrics

These are operational indicators for evaluating the feature, not additional acceptance criteria or release thresholds:

- Track the median time dispatchers take to confirm which parts are reserved for a job.
- Track reported inventory discrepancies between displayed availability and on-hand quantity minus active reservations.
- Track the rate of reservation requests rejected because the requested quantity exceeds availability.

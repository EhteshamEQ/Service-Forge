# Architecture Decision Record — Feature 2 Parts Reservation

Source of truth: `pipeline/features/feature-2-parts-reservation.md` (human-approved; "AC" = acceptance
criterion). Prior decision: `pipeline/decisions/feature-1-decisions.md` and
`pipeline/rules/technician-booking-conflicts.md`. Revision 1, responding to `pipeline/feature-2-parts-reservation/design-review.md`
(findings F1-F6; dispositions at the end of Impact).

## Context

Dispatchers reserve seeded, in-memory part stock for existing booked jobs and explicitly release
reservations (AC 1-7). The consequential risk is a check-then-act race: two requests for the last
unit each see "1 available" and both reserve it, breaking AC 1 (availability never negative) and AC 3.

Existing code (`backend/src/main/java/com/serviceforge/`, verified):
- `MockDataStore` is a `@Component` holding plain `ArrayList`s seeded in `@PostConstruct`, with an
  `AtomicLong` id sequence. It has no locking. `save(job)` is a bare `jobs.add`; `getAllJobs()` and
  `getJobsForTechnician()` read the live list (the latter via `stream()`).
- Layers are `model`, `data`, `service`, `controller`, `dto`. `JobController` maps
  `IllegalArgumentException` to 404 and `IllegalStateException` to 409 with an `ApiError(message)` body,
  using try/catch inside the handler method (no `@ControllerAdvice` exists).
- `Job` has a `JobStatus` of `SCHEDULED`, `COMPLETED` or `CANCELLED`; `status` is a non-volatile field
  with a public `setStatus`. There is no cancel endpoint.
- `TechnicianAvailabilityService.TRAVEL_BUFFER_MINUTES = 45` drives booking-conflict checks.

Constraints: no database or external service (AC 7, AGENTS.md); Feature 1 scheduling and the 45-minute
buffer are untouched (spec "Dependencies on Feature 1"); no expiry, stock adjustment, or automatic
release on cancel/reschedule (spec "Out of scope").

## Decision

**1. State and derivation.** Add `Part` (id, name, on-hand quantity) and `Reservation` (id, jobId,
partId, quantity, `ACTIVE`/`RELEASED` status, created time) to `model`. Seed parts and an empty
reservation list in `MockDataStore`; reservation ids come from a new `AtomicLong`. On-hand quantity is
never changed by reserve or release. **Available quantity is derived on every read** as
`onHand - sum(quantity of ACTIVE reservations for the part)`; it is not a stored counter. Release
therefore cannot double-restore stock, because there is nothing to increment, only a status flip.

**2. One lock, one protected path.** All reserve, release, list and availability reads/writes on parts
and reservations go through a new `PartsReservationService`, which delegates to store methods guarded
by a single dedicated lock object in `MockDataStore`.
- **Reserve** (inside the lock): validate quantity, find the job status, find the part (order amended, Addendum A1), require the job
  to be booked, compute availability, reject if `quantity > available`, then append the `ACTIVE`
  reservation. Check and write are one critical section, so exactly one of two requests for the last
  unit succeeds.
- **Release** (inside the lock): find the reservation; if `ACTIVE`, set `RELEASED`; if already
  `RELEASED`, change nothing. Stock is restored exactly once by construction.
- **Validate before mutate.** Every failure path throws before any write, so failed requests leave
  state unchanged (AC 3, AC 6).

**3. Concurrency contract (responds to F1, F2).**
- *Guarantee (invariant safety):* under any interleaving of reserve, release and list requests, (a)
  availability is never negative, (b) no oversell: the sum of ACTIVE quantities for a part never exceeds
  on-hand, (c) a reservation's stock is restored at most once. These hold because every read and write of
  parts and reservations happens inside the one lock, and failures throw before any write.
- *Not guaranteed:* error-code determinism against concurrent Feature 1 activity. A job booked or
  mutated at the same instant as a reserve request may be seen as not-yet-present (404) or with a stale
  status (409 vs 201). This is bounded to the instant of the race and never affects the invariants,
  because the job lookup only gates a reserve and a failed gate writes nothing. Job status can also
  change right after the check; that is accepted, since cancellation deliberately does not touch
  reservations (spec edge cases).
- *Job lookup (no Feature 1 behaviour change):* add one additive, read-only method to `MockDataStore`,
  for example `Optional<JobStatus> findJobStatus(Long id)`. It must not iterate the live list with an
  iterator or stream, because `ArrayList` iterators and spliterators check `modCount` and throw
  `ConcurrentModificationException` when `bookJob` adds concurrently. Instead it takes
  `jobs.toArray()` (JDK 17 `ArrayList.toArray` copies `elementData` up to `size` and does not check
  `modCount`, so it cannot throw CME), scans the copy, skips any `null` slot, and reads `status` once
  into a local variable. It returns a status value, not the live `Job`, via `Optional.ofNullable`: a
  racy read of the non-final `Job.status` (or a job slot) can yield `null`, and a `null` status is treated
  as "job not found" (404), so it cannot raise an NPE/500. Failure mode: a job that is
  being added at that instant may be missed (spurious 404), a status may be stale, or a `null` status
  may read as not found; none of these can break the invariants. No Feature 1 method, field, or buffer logic is edited, and the lookup does not take
  the Feature 1 path's (nonexistent) locks.
- *Reconciling the reviewer's "no 500" test:* the design makes the assertion true for **reserve and
  release requests** (the lookup cannot raise CME; responses are immutable snapshots). It does not make
  it true for the concurrent `bookJob` calls themselves, whose own unlocked path
  (`getJobsForTechnician` streaming the live list) may throw CME in Feature 1 code. The test therefore
  asserts only on reserve/release responses, targets a job created before the threads start (so the
  lookup is guaranteed to see it through thread-start happens-before), and does not assert on
  `bookJob` outcomes. Hardening Feature 1 would change Feature 1 code and is not adopted; see Open
  question 5.
- *Snapshots (F2):* `Part` and `Reservation` entities never leave the store or service. Every service
  return value is an immutable view (for example Java records `PartView(id, name, onHand, available)`
  and `ReservationView(id, jobId, partId, partName, quantity, status, createdAt)`) built inside the
  lock. List methods return an unmodifiable copy of views. Controllers and Jackson serialise only views,
  after the lock is released, so a response cannot show a torn or later-mutated state.

**4. Quantity and identifier validation (responds to F3).**
One rule: **`quantity` is accepted only if the JSON token is an integer literal that fits in `int` and
is at least 1.** Everything else returns 400 with an `ApiError` and unchanged state: missing, `null`,
`"2"` (string), `1.0`, `1e0`, `1.5`, `0`, negatives, values above `Integer.MAX_VALUE`, booleans,
arrays and objects. Jackson's default coercion (`ACCEPT_FLOAT_AS_INT`, numeric-string coercion) must not
be relied on and the application-wide `ObjectMapper` must not be reconfigured (that could change Feature 1
bodies). Implementation is local to the request DTO: bind `quantity` as a `JsonNode`/custom deserializer
and require `isIntegralNumber()` and `canConvertToInt()` (float tokens such as `1.0` and `1e0` fail
`isIntegralNumber()`), then range-check. `partId` in the body follows the same integer-token rule (long
range) when it is present. **One identifier rule (body and path):** an identifier that is present but
does not identify anything is 404, whether unknown (`99`) or not a valid id token (`"abc"`, `1.5`, `"7"`,
out of `long` range), the same as non-numeric path ids below. A `partId` that is missing or `null` is 400:
no identifier was supplied, so the request body is incomplete (invalid request shape) and there is nothing
to be "not found"; a path id cannot be missing, so this does not conflict. Reason: AC 6 makes 404 the
answer for identifiers that match nothing and reserves 400 for invalid quantities; a missing required
field is the only identifier case treated as 400, as a shape error.
- *Non-numeric or out-of-`long`-range path ids* (`/api/jobs/abc/reservations`,
  `/api/reservations/xyz/release`): **404 with `ApiError`.** Reason: AC 6 says identifiers that do not
  identify a job, part or reservation return not-found, and 400 is reserved by AC 6 for invalid
  quantities. The controller-local handler maps `MethodArgumentTypeMismatchException` to 404.
- Malformed JSON or an unreadable body (`HttpMessageNotReadableException`) is 400 with `ApiError`.

**5. Error mapping and handler scope (responds to F6).** Use dedicated exceptions (not-found,
invalid-request, conflict) rather than reusing `IllegalArgumentException` (which `JobController` maps to
404, so it would mislabel a bad quantity). Handling is a **controller-local `@ExceptionHandler`
methods in the new `PartsReservationController`** (or, if shared code is wanted, a `@ControllerAdvice`
restricted with `assignableTypes = PartsReservationController.class`). A global unscoped
`@ControllerAdvice` is prohibited because it would also intercept `JobController` failures such as
`MethodArgumentNotValidException` from `@Valid` and change Feature 1 error bodies. Mapping, all as
`ResponseEntity<ApiError>`:
- 404: unknown part, job, or reservation id; non-numeric path id; present but non-integer, mistyped or
  out-of-range body `partId` (item 4).
- 400: invalid quantity; missing or `null` `partId`; unreadable body.
- 409: quantity exceeds availability; job exists but is not booked (Open question 2).
Other framework errors (405, 415) stay Spring defaults; they are not named by the spec.

**6. API (assumed; the spec does not name paths, see Assumption A2).**
- `GET /api/parts` and `GET /api/parts/{partId}`: part view with on-hand and derived available quantity.
- `POST /api/jobs/{jobId}/reservations` with body `{partId, quantity}`: 201 with the reservation view.
- `GET /api/jobs/{jobId}/reservations`: reservation views with part, quantity, status (AC 4).
- `POST /api/reservations/{reservationId}/release`: 200 with the reservation view (now `RELEASED`).

**7. Feature 1 isolation.** Do not modify `TechnicianAvailabilityService` (superseded for that class by Addendum A2), `TRAVEL_BUFFER_MINUTES`,
`bookJob`, `Job`, or booking-conflict logic. The only touch on Feature 1 data is the additive read-only
`findJobStatus` in `MockDataStore` (item 3). Cancel and reschedule paths do not call into reservations
(no auto-release); a dispatcher releases explicitly, then reserves again for another job.

**Reconciliation of the prior ADR**
- **Request ID / idempotent repeat: removed.** The approved spec has no request ID and no idempotency
  criterion. A required request ID changes the API contract; an optional one adds de-duplication
  semantics (key storage, scope, conflicting-payload handling) the spec never asked for. It is raised as
  Open question 1. Reservation identity is a server-generated id only. The current design review
  concurs with the removal.
- **"Reservation critic gate" and untrusted job notes: removed** (superseded by Addendum A3: the critic was built in Session B4). Neither the spec nor the pipeline
  registry defines a critic stage, and there is no job-notes input in this feature. Validation is
  deterministic and sits in the protected path (item 2).

## Reason

Making check and write a single critical section, with availability derived from active reservations,
meets AC 1, 3 and 5 with the fewest moving parts. It matches the existing in-memory `MockDataStore`
approach (AC 7) and needs no new infrastructure. Stating the guarantee as invariant safety, not error
determinism, keeps the design honest about the unlocked Feature 1 list without editing Feature 1.

**Alternative A, stored `available` counter decremented on reserve and incremented on release:**
rejected. It adds a second source of truth that can drift, and exactly-once restore depends on every
release path remembering a guard. **Alternative B, per-part locks or `ConcurrentHashMap.compute`:**
rejected for now (the reviewer agrees). It is finer-grained than a single-process training store needs,
and it complicates cross-entity checks (job, part, reservation). One lock is simpler to reason about and
test. **Alternative C, auto-expiring holds or auto-release on cancel:** rejected; explicitly out of scope.
**Alternative D, making Feature 1's job list thread-safe (synchronised or `CopyOnWriteArrayList`) so the
lookup is exact:** rejected here because it modifies Feature 1 code; raised as Open question 5.

## Impact

- **Risk: race on the last unit.** Mitigation: single critical section; falsifying test runs N=50
  concurrent reserves against a part with 1 available and asserts exactly one 201, the rest 409,
  available quantity 0, and exactly one ACTIVE reservation.
- **Risk: unlocked Feature 1 job list.** Mitigation: the Concurrency contract (item 3): copy-based
  read-only lookup, no live iteration, failure mode stated, invariants unaffected. Residual: spurious
  404/409 only at the instant of a concurrent job change; `bookJob` itself may still fail under
  concurrency (pre-existing).
- **Risk: single-process only.** The lock does not protect multiple instances; a multi-instance or
  persistent deployment needs a new decision (out of scope, AC 7).
- **Risk: quantity coerced by Jackson.** Mitigation: item 4 plus tests below.
- **Required tests:**
  - Full-availability reserve leaves 0; over by one is 409 and changes nothing.
  - Concurrency: 50 threads reserve the last unit while other threads call `bookJob`; assert on reserve
    responses only (exactly one 201, rest 409, no 500), available 0, one ACTIVE reservation, using a job
    created before the threads start. The `bookJob` threads must catch and discard any exception
    (Feature 1's unlocked path may throw), not merely skip asserting on them, so a Feature 1 failure
    cannot fail the test. Separately, 50 concurrent releases of one reservation restore
    availability exactly once and all return the same status code (200 under the Open question 3
    default; the assertion changes if that default changes).
  - `findJobStatus` null-safety: a `null` job slot or `null` status yields not-found (404), never an
    NPE/500 (unit test on the lookup with a null status and a null slot).
  - Repeat release leaves availability unchanged.
  - Quantity matrix, each 400 with state unchanged: `"2"`, `1.0`, `1e0`, `1.5`, `null`, missing, `0`,
    `-1`, `2147483648`; missing or `null` `partId`; malformed JSON. Valid integer `1` succeeds.
  - Unknown part, job and reservation ids are 404 and change nothing; non-numeric path ids are 404; body
    `partId` of `"abc"`, `"7"`, `1.5` or out of `long` range is 404 and changes nothing.
  - Job-not-booked reserve is 409 and changes nothing. The cancelled-job tests set status by calling
    `Job.setStatus(JobStatus.CANCELLED)` directly on the stored job (test code only), because no cancel
    endpoint exists and none is to be added. After that, the job's reservations stay `ACTIVE`, and
    list/release behave per the Open question 4 default.
  - A Feature 1 `@Valid` failure on `POST /api/jobs` still returns its existing body (guards F6).
  - Responses are built from views (a test that the service returns no live `Reservation`/`Part`).
  - The existing 45-minute buffer tests pass unchanged.
- **Traceability:** AC 1/5 to items 1-2; AC 2/3 to item 2 and 3; AC 4 to item 6; AC 6 to items 2, 4, 5;
  AC 7 to items 1-2 and Reason; Feature 1 dependency and buffer to item 7.

**Assumptions** (marked; not in the spec)
- A1: "Booked job" means `JobStatus.SCHEDULED`. `COMPLETED` and `CANCELLED` are not booked.
- A2: Endpoint paths, `partId` as a numeric id, and the response shapes in item 6 are design choices.
  The spec names none.
- A3: Validation precedence is body/quantity shape (400), then unknown ids (404), then job not booked
  (409), then insufficient stock (409). The spec does not order these.
- A5: Seed data (a few parts with small on-hand quantities, including one at quantity 1 for the race
  test) is illustrative.
- (Former A4 is now Open question 4.)

**Open questions for a human** (not decided here; no scope invented)
1. **Duplicate submissions.** The spec is silent. Without a request ID, a retried reserve creates a
   second valid reservation (which cannot oversell and can be released). Should idempotency be added
   (a requirements change), or accepted as is? Default: accepted as is.
2. **Job not booked.** The spec requires rejection but gives no status code. Default: 409 (state
   conflict). The alternative is 400.
3. **Repeat release.** The spec requires no second restore but gives no status code. Default: 200 with
   the `RELEASED` reservation and no state change. The alternative is 409.
4. **List and release for jobs that are not booked (cancelled or completed).** AC 4 says "reservations
   associated with a booked job" and the edge cases say a non-booked job is rejected. Read literally,
   listing a cancelled job's reservations would be rejected. But cancellation does not release (spec
   edge case), so a literal reading could strand stock on a cancelled job's ACTIVE reservation unless
   release is allowed. Default pending the answer: list and release are allowed for any existing job
   and any existing reservation regardless of job status; only reserve requires a booked job. The
   alternative is to reject list/release for non-booked jobs with the Question 2 status code, with
   release by reservation id still allowed so stock can be freed.
5. **Feature 1 thread-safety (non-blocking).** The Feature 1 job list is an unlocked `ArrayList`, so
   concurrent `bookJob` calls can themselves throw `ConcurrentModificationException`. Making that safe
   (and the Feature 2 job lookup exact) requires editing Feature 1 code, which this ADR does not do.
   Should a separate Feature 1 hardening task be raised? Default: no change; Feature 2 tests do not
   depend on it.

## Review disposition (design-review.md, round 1)

| Finding | Disposition |
|---|---|
| F1 unlocked job read | Accepted. Concurrency contract (item 3): invariant-safety guarantee, copy-based `findJobStatus` with stated failure mode. The reviewer's "no 500" test is adopted but narrowed to reserve/release responses with a pre-existing job; it cannot cover `bookJob`'s own responses without editing Feature 1, so that is Open question 5. |
| F2 mutable objects escape lock | Accepted. Immutable views built inside the lock; entities never returned (item 3, tests). |
| F3 quantity rule | Accepted. Single integer-token rule, including `"2"`, `1.0`, `1e0` (item 4). Non-numeric path ids: 404, reason stated. |
| F4 A4 as a question | Accepted. A4 removed; now Open question 4 with a stated default. |
| F5 cancel test | Accepted. Tests call `Job.setStatus` directly; no endpoint added. |
| F6 handler scope | Accepted. Controller-local `@ExceptionHandler` (or `assignableTypes`-scoped advice); global advice prohibited (item 5); regression test added. |

Declined: nothing outright. The one narrowing is the test scope in F1 described above.

**Round 2 (Ready, non-blocking clarifications):** all accepted. (1) `findJobStatus` null-safety via
`Optional.ofNullable`, null as 404 (item 3, tests); (2) one identifier rule: present-but-unmatched
`partId` is 404, missing/`null` is 400 (items 4-5, tests); (3) `bookJob` threads catch and discard
exceptions; concurrent-release status assertion tied to Open question 3 default (tests).

**Downstream artifacts (update, 2026-12-09):** the earlier note here said `implementation-plan.md` still
carried the request ID (T-01), idempotent release wording (T-02) and a critic task. That is resolved: the plan was
revised after this ADR was approved and now matches it (no request ID, no critic task). To stop this recurring,
the pipeline now derives the plan in a separate `planning` stage after the design is approved (see
`pipeline/orchestration.md`).

## Addenda (human-approved 2026-12-10)

The human approved these changes on 2026-12-10 ("I explicitly give approval on any human pending decisions"), closing the open items of `feature-2-decisions.md`.

- **A1. Check order.** `reserve` validates the quantity, then finds the **job** status, then the **part**, then requires a booked job, then checks stock. Only the 404 message differs from the original text when both ids are unknown; statuses and precedence (400, then 404, then 409, then 409) are unchanged. The code and its tests stay as built.
- **A2. Item 7 and Feature 1.** `TechnicianAvailabilityService` may carry the read-only availability adapter added in Session B3 (design section 9): `checkAvailability` and the extracted `overlapsWithBuffer`. Booking behaviour and `TRAVEL_BUFFER_MINUTES` are unchanged and covered by the Feature 1 tests.
- **A3. Scope of Feature 2.** The dispatcher MCP server with its three tools, the reservation critic, the lockout, `JobLocks` and the dispatch brief (Sessions B3 and B4) belong to Feature 2's delivery. Their authority is `tool-design.md` and `security-design.md`; the "critic removed" statement in the Reason section is superseded.

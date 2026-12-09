# Feature 2 (Parts Reservation) - developer traceability table

Written after the build as a document only; no code, test or config was changed to produce it. It answers review item DSN-02 (`docs/reviews/feature-2-parts-reservation-review-run2.md`).
It makes no claim about test results; test evidence belongs to `validation-results.md`.

Sources used for the "Traced to" column (line numbers are of the files as they stand now):

- **ADR n** = `architecture-adr.md` Decision item n (item 1 l.31-36, item 2 l.38-48, item 3 l.50-85, item 4 l.87-107, item 5 l.109-121, item 6 l.123-127, item 7 l.129-132), **ADR A1/A2/A3/A5** = its Assumptions (l.198-206), **ADR Q2/Q3/Q4** = its Open questions (l.208-228).
- **T-01..T-06** = `implementation-plan.md` rows (l.3-8). **AC n** = `pipeline/features/feature-2-parts-reservation.md` acceptance criteria (l.50-56).
- **B3 s.n** = `tool-design.md` section n. **B4 s.n** = `security-design.md` section n.
- **Review fix, run 1** = added after the ADR, plan and designs were approved, in response to a code-review finding. These elements have **no ADR line, plan task or design section**; the finding id is their only trace. The decisions log (`pipeline/decisions/feature-2-decisions.md`, "Session C2" entry, l.76-86) now records them in prose, but the ADR and plan do not.
- **RATIFIED ADDITION** = was UNTRACED when the table was written; the human ratified it on 2026-12-10 (section 'Ratification' below, decisions log C2 entry). **UNTRACED** = no ADR line, plan task, design section or review-fix id was found; listed again under FLAGS. Nothing was invented to fill a gap.

Scope note: the table covers the files named in the task. `app.module.ts`, `app.component.html`, `MCP __init__.py`, `__main__.py` and all test files are not rows here.
Feature 1 code that Feature 2 did not touch (technician and job seeding, `bookJob`, `TRAVEL_BUFFER_MINUTES`) is not listed.

## 1. Backend model (`backend/src/main/java/com/serviceforge/model/`)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `Part` (id, name, onHandQuantity; all final) | class | ADR 1 (l.31); T-01 | Part.java:7-17 |
| `Part.getId`, `getName`, `getOnHandQuantity` | methods | ADR 1 "on-hand never changed by reserve or release" (no setter exists); T-01 done check | Part.java:19-29 |
| `Reservation` (id, jobId, partId, quantity, createdAt final; status mutable) | class | ADR 1 (l.31-33: id, jobId, partId, quantity, ACTIVE/RELEASED status, created time); T-01 | Reservation.java:10-27 |
| `Reservation.getId/getJobId/getPartId/getQuantity/getCreatedAt/getStatus` | methods | ADR 1; T-01 | Reservation.java:29-51 |
| `Reservation.setStatus(ReservationStatus)` | method | ADR 2 Release "set RELEASED" (l.45-46); only caller is `PartsReservationService.release` | Reservation.java:53-55; PartsReservationService.java:88 |
| `ReservationStatus` { ACTIVE, RELEASED } | enum | ADR 1 (l.32); T-01 | ReservationStatus.java:3-6 |

## 2. Backend DTOs (`dto/`)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `PartView(Long id, String name, int onHand, int available)` | record | ADR 3 Snapshots (l.82); ADR 6; T-01 | PartView.java:4 |
| `ReservationView(id, jobId, partId, partName, quantity, status, createdAt)` | record | ADR 3 Snapshots (l.83); ADR 6; T-01 | ReservationView.java:8-9 |
| `CreateReservationRequest` with `partId`, `quantity` bound as `JsonNode`, getters and setters | class, fields | ADR 4 (l.93-96: "bind quantity as a JsonNode", partId follows the same rule); T-03 | CreateReservationRequest.java:12-31 |
| `CreateReservationRequest.validatedQuantity()` | method | ADR 4 one rule: integer token, fits int, at least 1 (l.88-90); T-03 done check | CreateReservationRequest.java:38-46 |
| `CreateReservationRequest.validatedPartId()` | method | ADR 4 identifier rule: missing or null is 400, present but not an integer token or out of long range is 404 (l.96-102); T-03 | CreateReservationRequest.java:52-60 |
| `validatedPartId` uses `RequestText.capForEcho(partId.asText())` in the 404 text | call | **SEC-04, review fix, run 1** (no ADR line) | CreateReservationRequest.java:57 |
| `validatedQuantity` uses `RequestText.QUANTITY_AT_LEAST_ONE` | call | **QL-02, review fix, run 1** (no ADR line) | CreateReservationRequest.java:43 |
| `RequestText` (final utility class, private constructor) | class | **SEC-04 / QL-02, review fix, run 1** (no ADR line, plan task or design section) | RequestText.java:7-16 |
| `RequestText.MAX_ECHO_LENGTH = 80` | constant | **SEC-04, review fix, run 1** (no ADR line). The value 80 matches the sanitiser name limit in B4 s.6 but is not derived from it | RequestText.java:10 |
| `RequestText.capForEcho(String)` | method | **SEC-04, review fix, run 1** (no ADR line); used by `PartsReservationController.handleBadPathId` and `CreateReservationRequest.validatedPartId` | RequestText.java:22-32; PartsReservationController.java:73 |
| `RequestText.QUANTITY_AT_LEAST_ONE` | constant | **QL-02, review fix, run 1** (no ADR line); one definition shared by `CreateReservationRequest` and `PartsReservationService`. The wording is the 400 text recorded in B3 s.4 (l.48) | RequestText.java:13; CreateReservationRequest.java:43; PartsReservationService.java:48 |

## 3. Backend service (`service/`)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `PartsReservationService` (constructor takes `MockDataStore`) | class, ctor param | ADR 2 (l.38-40); T-02; constructor injection per AGENTS.md | PartsReservationService.java:21-28 |
| `listParts()` | method | ADR 6 `GET /api/parts`; ADR 3 unmodifiable copy of views (l.84); T-02 | PartsReservationService.java:30-35 |
| `getPart(Long)` | method | ADR 6 `GET /api/parts/{partId}`; T-02 | PartsReservationService.java:37-39 |
| `reserve(Long jobId, Long partId, int quantity)` | method | ADR 2 Reserve (l.41-45); ADR 3 job lookup; ADR A1 (SCHEDULED is booked); ADR A3 precedence; AC 2, AC 3; T-02 | PartsReservationService.java:45-65 |
| `reserve`: quantity check inside the lock | step | ADR 2 "validate quantity" (l.41); ADR 4; QL-02 uses the shared message | PartsReservationService.java:47-49 |
| `reserve`: job lookup then part lookup | step | ADR 2 lists part then job; code is job then part: **see FLAG F-01** | PartsReservationService.java:50-52 |
| `reserve`: not-booked conflict (409) | step | ADR 5 (l.120); ADR Q2 default; ADR A1 | PartsReservationService.java:53-56 |
| `reserve`: `quantity > available` conflict (409), then `store.addReservation` | step | ADR 2 (l.43-44); AC 3 | PartsReservationService.java:57-62 |
| `listReservationsForJob(Long)` | method | ADR 6 `GET /api/jobs/{jobId}/reservations`; AC 4; ADR Q4 default (any existing job, any status) | PartsReservationService.java:68-77 |
| `release(Long)` | method | ADR 2 Release (l.45-46); ADR 6; ADR Q3 default (repeat release is 200, no change); AC 5; T-02 | PartsReservationService.java:83-92 |
| `requirePart(Long)` (private) | helper | ADR 5 (404 for unknown part); T-02 | PartsReservationService.java:96-99 |
| `availableOf(Part)` (private) | helper | ADR 1 "available is derived on every read" (l.34-35); AC 1 | PartsReservationService.java:101-103 |
| `toView(Part)`, `toView(Reservation, Part)` (private) | helpers | ADR 3 Snapshots (l.81-85); T-01 done check "no entity leaves the store/service" | PartsReservationService.java:105-112 |
| `ResourceNotFoundException(String)` | class | ADR 5 (l.109-110, 404); spec artifacts list; T-03 | ResourceNotFoundException.java:4-8 |
| `InvalidRequestException(String)` | class | ADR 5 (400); T-03 | InvalidRequestException.java:4-8 |
| `ReservationConflictException(String)` | class | ADR 5 (409); T-03 | ReservationConflictException.java:4-8 |

## 4. Backend controller (`controller/PartsReservationController.java`)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `PartsReservationController` (constructor takes `PartsReservationService`) | class, ctor param | ADR 5, 6; T-03; constructor injection per AGENTS.md | PartsReservationController.java:28-35 |
| `GET /api/parts` -> `listParts()` | endpoint | ADR 6 (l.124); T-03 | PartsReservationController.java:37-40 |
| `GET /api/parts/{partId}` -> `getPart(Long)` | endpoint | ADR 6 (l.124); T-03 | PartsReservationController.java:42-45 |
| `POST /api/jobs/{jobId}/reservations` -> `reserve(Long, CreateReservationRequest)`, 201 | endpoint | ADR 6 (l.125); AC 2; T-03 | PartsReservationController.java:47-54 |
| `reserve`: quantity validated before partId, then service | step | ADR A3 precedence (body shape 400, then ids 404, then 409) | PartsReservationController.java:50-53 |
| `GET /api/jobs/{jobId}/reservations` -> `listReservations(Long)` | endpoint | ADR 6 (l.126); AC 4; T-03 | PartsReservationController.java:56-59 |
| `POST /api/reservations/{reservationId}/release` -> `release(Long)`, 200 | endpoint | ADR 6 (l.127); AC 5; T-03 | PartsReservationController.java:61-64 |
| `handleNotFound(ResourceNotFoundException)` -> 404 `ApiError` | exception handler | ADR 5 (controller-local `@ExceptionHandler`, no global advice); T-03 | PartsReservationController.java:66-69 |
| `handleBadPathId(MethodArgumentTypeMismatchException)` -> 404 `ApiError` | exception handler | ADR 4 non-numeric path ids are 404 (l.103-106); T-03. Message prefix "No such identifier: " is design-silent: **FLAG F-07** | PartsReservationController.java:71-74 |
| `handleBadPathId` echoes `RequestText.capForEcho(...)` | call | **SEC-04, review fix, run 1** (no ADR line) | PartsReservationController.java:73 |
| `handleInvalid(InvalidRequestException)` -> 400 `ApiError` | exception handler | ADR 5 (l.119); T-03 | PartsReservationController.java:76-79 |
| `handleUnreadable(HttpMessageNotReadableException)` -> 400 `ApiError` | exception handler | ADR 4 (l.107); T-03 | PartsReservationController.java:81-84 |
| `handleConflict(ReservationConflictException)` -> 409 `ApiError` | exception handler | ADR 5 (l.120); T-03 | PartsReservationController.java:86-89 |

## 5. Backend data store (`data/MockDataStore.java`, Feature 2 additions only)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `parts` list, `reservations` list | fields | ADR 1 (l.32-33); T-01 | MockDataStore.java:35-36 |
| `reservationIdSequence` (`AtomicLong`) | field | ADR 1 (l.33-34); T-01 | MockDataStore.java:37 |
| `partsLock` (`ReentrantLock`) | field | ADR 2 "single dedicated lock object" (l.39-40); T-02 | MockDataStore.java:38 |
| Seeded parts 1-4 (part 4 has quantity 1) | seed data | ADR A5; T-01 ("incl. one at quantity 1"). Part 4's name is also relied on in B3 s.12 (l.225) | MockDataStore.java:42-46 |
| `findJobStatus(Long)` | method | ADR 3 job lookup (l.61-72); T-02 | MockDataStore.java:106-108 |
| `findStatusIn(Object[], Long)` (package-visible static) | method | ADR 3 copy-based scan, skip null slot, `Optional.ofNullable` (l.64-69); ADR Impact test "findJobStatus null-safety" (l.181-182) needs a seam, but the ADR does not name this method: **FLAG F-08** | MockDataStore.java:110-122 |
| `withPartsLock(Supplier<T>)` | method | ADR 2 (l.38-40); decisions log "one lock around check and write" (l.12-15); T-02 | MockDataStore.java:125-132 |
| `allParts()` | method | ADR 2; T-02 | MockDataStore.java:135-138 |
| `findPart(Long)` | method | ADR 2 Reserve "find the part"; T-02 | MockDataStore.java:141-144 |
| `findReservationsForJob(Long)` | method | ADR 6 list; AC 4; T-02 | MockDataStore.java:147-152 |
| `findReservation(Long)` | method | ADR 2 Release "find the reservation"; T-02 | MockDataStore.java:155-158 |
| `activeQuantityFor(Long)` | method | ADR 1 "sum(quantity of ACTIVE reservations for the part)"; AC 1 | MockDataStore.java:161-167 |
| `addReservation(Long, Long, int)` | method | ADR 2 "append the ACTIVE reservation"; ADR 1 | MockDataStore.java:170-176 |
| `requirePartsLock()` (private, throws `IllegalStateException` when the lock is not held) | helper | ADR 2 requires every access inside the lock; the refuse-to-run guard itself is design-silent: **FLAG F-08** | MockDataStore.java:178-182 |

## 6. Backend application and configuration

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `ServiceForgeApplication.corsConfigurer(@Value serviceforge.cors.allowed-origin)` | bean, ctor param | **QL-03 / SEC-06, review fix, run 1** (no ADR line; the ADR does not mention CORS) | ServiceForgeApplication.java:17-20 |
| CORS mapping on `/api/**`, one explicit origin, no wildcard | config | **QL-03 / SEC-06, review fix, run 1** | ServiceForgeApplication.java:24-25 |
| Allowed methods limited to GET, POST, OPTIONS | config | **QL-03 / SEC-06, review fix, run 1** | ServiceForgeApplication.java:23-26 |
| Default origin `http://localhost:4200` in the `@Value` placeholder | default | **QL-03 / SEC-06, review fix, run 1** | ServiceForgeApplication.java:19 |
| `serviceforge.cors.allowed-origin=http://localhost:4200` | property | **QL-03 / SEC-06, review fix, run 1** (no ADR line) | application.properties:6-8 |
| `server.address=127.0.0.1` | property | **RM-01, review fix, run 1** (no ADR line; risk report C-3 cites it as a mitigation, but C-3 is not a design) | application.properties:3-4 |

## 7. Backend technician-availability endpoint (B3 additive change to Feature 1 files)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `TechnicianAvailabilityService.checkAvailability(Long, LocalDateTime, LocalDateTime, Long)` | method | B3 s.9 (l.176-177); decisions log B3 (l.31-32). **Conflicts with ADR 7, which forbade editing this service: FLAG F-02** | TechnicianAvailabilityService.java:75-87 |
| Conflict choice: earliest `startTime`, lowest id on a tie; `excludeJobId` null or unknown ignored | rule | B3 s.9 (l.186-188) | TechnicianAvailabilityService.java:80-83 |
| `TechnicianAvailabilityService.overlapsWithBuffer(...)` (package-visible static helper) | method | B3 s.9 "extract the overlap arithmetic ... into a small package-visible helper taking raw times" (l.174-176) | TechnicianAvailabilityService.java:93-100 |
| `hasReservationOverlap(Job, ...)` now delegates to the helper (private) | method | B3 s.9 "bookJob calls it, behaviour unchanged" | TechnicianAvailabilityService.java:89-91 |
| `TechnicianAvailabilityView(technicianId, available, bufferMinutes, conflictingJobId)` | record | B3 s.9 (l.178-180) | TechnicianAvailabilityView.java:4-5 |
| `GET /api/technicians/{id}/availability?start&end[&excludeJobId]` -> `TechnicianController.checkAvailability` | endpoint | B3 s.9 (l.178-183) | TechnicianController.java:54-78 |
| Params declared `@RequestParam(required = false) String`, parsed in the method, no `@ExceptionHandler` | design detail | B3 s.9 (l.180-183) | TechnicianController.java:55-58 |
| Precedence: unknown technician 404 first, then 400 for bad params or `start >= end` | rule | B3 s.9 (l.184-185) | TechnicianController.java:59-70 |
| `parseDateTime(String, String)`, `parsePositiveId(String, String)` (private) | helpers | B3 s.9 "parsed inside the method; each failure returns 400 with an ApiError". The message texts are design-silent: **FLAG F-07** | TechnicianController.java:80-102 |

## 8. MCP server (`tools/serviceforge_dispatch_mcp/serviceforge_dispatch_mcp/`)

### 8.1 server.py

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `create_server(settings, client, clock)` | function, params | B3 s.1, s.13 (stub backend), s.6 ("today" from the host clock) | server.py:327-338 |
| `main()` (stdio, exit 2 on bad settings) | function | B3 s.8 "stdio only"; B4 s.7.1 item 10 "invalid values rejected at startup" | server.py:588-594 |
| `Settings` (`base_url`, `max_reserve_quantity` 5, `max_session_units` 10, `max_units_per_job` 5, `max_critic_blocks` 3, `read_only`, `timeout_seconds` 5.0, `critic_deadline_seconds` 8.0) | dataclass, fields | B3 s.5.3 (l.104-105); B4 s.4 guardrail 5 (l.93); B3 s.8 (5 s timeout); B4 s.5.1 (8 s deadline) | server.py:74-83 |
| `Settings.base_url` / `SERVICEFORGE_BASE_URL` | field, env var | **RATIFIED ADDITION** (human, 2026-12-10) (only `tools/serviceforge_dispatch_mcp/README.md:57` documents it): **FLAG F-04** | server.py:76, 103 |
| `Settings.from_env` (`positive()` parser, `SERVICEFORGE_READ_ONLY` fail-safe parse) | method | B4 s.4 guardrail 5 (l.93: "unset/empty/false/0/no/off = writable, any other value = read-only"); B4 s.7.1 item 7 and 10 | server.py:85-110 |
| `SessionBudget` (`take`, `refund`, `remaining`) | class | B3 s.5.3 (l.108-111: atomic take before the POST, refund on definitive failure); B4 s.3.3 | server.py:113-136 |
| `CriticState` (`record_block`, `blocks`, `locked_out`) | class | B4 s.4 guardrail 5 `SERVICEFORGE_MAX_CRITIC_BLOCKS`; B4 s.5.3 lockout; threat T11 | server.py:139-158 |
| `BriefError` | exception | B3 s.6 "if any call fails, the resource read fails" | server.py:161-162 |
| `error_result`, `_sentence`, `_unexpected`, `_down` | functions | B3 s.4 tool error format and catch-all texts (l.61-73); B4 s.6 (message limit 300) | server.py:165-179 |
| `describe_read_failure` | function | B3 s.4 fixed hints and read-failure texts (l.61-73) | server.py:182-189 |
| `describe_write_failure` | function | B3 s.4 (l.65-71: hint by message prefix, "outcome unknown", refused connection means nothing was sent) | server.py:192-206 |
| `block_message(Verdict, reason)` | function | B4 s.5.3 block text (l.138); B4 s.5.1 CRT-ERR reasons; B4 s.6 (no note text) | server.py:209-215 |
| `check_id(name, value)` lower bound (`>= 1`) | function | B3 s.5 input rules ("int >= 1"); boundary text in B3 s.5.3 (l.106-107) | server.py:218-220 |
| `MAX_ID` and the "is too large" text in `check_id` | constant, branch | **RATIFIED ADDITION** (human, 2026-12-10): **FLAG F-05** | server.py:29, 221-222 |
| `check_window(name, value)`, `LOCAL_DATE_TIME` | function, regex | B3 s.5.1 (l.85-87: ISO-8601 local, with or without seconds). Fraction limit of 6 digits is design-silent: **FLAG F-06** | server.py:34, 226-233 |
| Constants `BRIEF_LIMIT_BYTES` 2048, `BRIEF_MAX_TECHNICIANS` 10, `BRIEF_MAX_RESERVATIONS_PER_JOB` 5, `AFTERNOON_START_HOUR` 12 | constants | B3 s.6 (l.130-139) | server.py:30-33 |
| Hint and instruction constants (`HINT_*`, `INSTRUCTIONS`) | constants | B3 s.4 (l.61-66); B4 s.8 (server instructions, 232 chars) | server.py:36-47 |
| Argument types `JobIdArg`, `PartIdArg`, `TechnicianIdArg`, `QuantityArg`, `WindowArg`, `ExcludeJobArg` | type aliases | B3 s.5.1-5.3 inputs | server.py:49-66 |
| `JobNotesArg` (optional `jobNotes`) | type alias | B4 s.3.1 (l.37-38); B3 s.16 amendment | server.py:67-71 |
| `get_technician_availability(technicianId, windowStart, windowEnd, excludeJobId)` | MCP tool | B3 s.5.1; read-only annotations | server.py:349-391 |
| `get_part_stock(partId)` | MCP tool | B3 s.5.2 | server.py:393-415 |
| `reserve_part_for_job(jobId, partId, quantity, jobNotes)` | MCP tool | B3 s.5.3; B4 s.5.1 order (l.103-115); annotations destructive true, idempotent false | server.py:467-518 |
| Order in `reserve_part_for_job`: ids, read-only, lockout, per-call cap, budget peek, notes screen, lock | order | B4 s.5.1 items 1-4 (l.105-108) | server.py:483-516 |
| `_guarded_reserve(job_id, part_id, quantity, notes_screened)` | function | B4 s.5.1 steps 4a-4c (critic read, budget, POST under the lock) and the cancellation shield (l.109-114) | server.py:417-465 |
| `asyncio.shield` around `_guarded_reserve` | control | B4 s.5.1 (l.111-113); B4 s.7.1 item 12 | server.py:516-518 |
| `budget_exhausted(quantity, remaining)` | function | B3 s.5.3 (l.108-109) boundary text | server.py:341-345 |
| `parts_catalog()` resource `serviceforge://catalog/parts` | resource | B3 s.6 (l.124-125) | server.py:522-539 |
| `dispatch_brief()` resource `serviceforge://session/dispatch-brief` | resource | B3 s.6 (l.126-141) | server.py:541-554 |
| `build_brief(client, now)` | function | B3 s.6 (shape, size policy, no customer names, 1 + N + M calls) | server.py:240-295 |
| `_json(value)` | helper | B3 s.6 size policy (serialised size) | server.py:236-237 |
| `prep_job_dispatch(jobId)` prompt `prep-job-dispatch` | prompt | B3 s.7; B4 s.5.3 (notesScreened wording, CAP-01 single retry) and s.7.1 item 8 (notes pinned verbatim) | server.py:558-583 |
| `JobLocks` (`__init__`, `__len__`, `hold`), reference-counted per-job lock table | class | **QL-06, review fix, run 1** (no ADR line) for the reference counting and the bounded table. The per-job lock it implements is specified in B4 s.5.1 item 4 (l.108-109) | server.py:298-324 |
| `server.job_lock_entries = job_locks.__len__` | test seam | **QL-06, review fix, run 1** (no ADR line) | server.py:339 |
| `job_locks = JobLocks()` used by `_guarded_reserve` | wiring | **QL-06, review fix, run 1**; B4 s.5.1 item 4 | server.py:337, 420 |

### 8.2 critic.py

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `MAX_NOTES_CHARS = 500` | constant | B4 s.5.2 INJ-07 (l.127); B3/B4 "notes up to 500 chars" | critic.py:15 |
| `MAX_RESERVATION_ITEMS = 200` | constant | B4 s.5.2 CRT-ERR "list over 200 items" (l.130) | critic.py:16 |
| `KNOWN_STATUSES` {ACTIVE, RELEASED} | constant | B4 s.5.2 CRT-ERR "unknown status"; s.6 | critic.py:17 |
| `DESCRIPTIONS` (INJ-01..07, DUP-01, CAP-01, CRT-ERR) | table | B4 s.5.2 rule table (l.119-130); fixed sentences per B4 s.5.3 | critic.py:20-31 |
| `COUNTS_TOWARD_LOCKOUT` | constant | B4 s.5.2 (l.134: INJ-*, DUP-01 and CAP-01 count; CRT-ERR does not) | critic.py:32 |
| `_CONFUSABLES` (small Cyrillic and Greek fold) | table | B4 s.3.2 T6 "small confusable fold"; B4 s.12 disposition | critic.py:34-40 |
| INJ-01 patterns | rule | B4 s.5.2 INJ-01 | critic.py:49-52 |
| INJ-02 patterns | rule | B4 s.5.2 INJ-02 | critic.py:53-63 |
| INJ-03 patterns | rule | B4 s.5.2 INJ-03 (narrow, so "warranty approved by manager" passes) | critic.py:64-69 |
| INJ-04 patterns | rule | B4 s.5.2 INJ-04 | critic.py:70-75 |
| INJ-05 patterns | rule | B4 s.5.2 INJ-05 | critic.py:76-82 |
| INJ-06 patterns | rule | B4 s.5.2 INJ-06 | critic.py:83-91 |
| `_BULK_NUMBER`, `_BULK_NUMBER_LIMIT = 50` | pattern, threshold | INJ-04 (B4 s.5.2 l.124 "bulk or unbounded language"); the numeric threshold 50 is design-silent: **FLAG F-06** | critic.py:93-94, 153-158 |
| `CriticDataError` | exception | B4 s.5.2 CRT-ERR (fail closed) | critic.py:97-98 |
| `Finding(rule, description)` | dataclass | B4 s.5.3 block text uses rule id plus fixed description | critic.py:101-104 |
| `Verdict(approved, findings, notes_screened)`; `rule_ids`, `counts_toward_lockout` | dataclass, properties | B4 s.3.1 (`notesScreened`); s.5.2 (l.134) | critic.py:107-119 |
| `_hidden_characters(raw)` | function | B4 s.5.2 INJ-07 "hidden/control/zero-width/bidi characters present (checked on the raw string)" | critic.py:122-123 |
| `normalize(raw)` (NFKC, fold, strip Cc/Cf, collapse, lower) | function | B4 s.3.2 T6; s.5.2 INJ-06 | critic.py:126-130 |
| `ReservationCritic.__init__(max_units_per_job=5)` | ctor param | B4 s.4 guardrail 5 `SERVICEFORGE_MAX_UNITS_PER_JOB` (default 5) | critic.py:133-135 |
| `ReservationCritic.finding(rule)` | method | B4 s.5.2 (CAP-01 text carries the limit) | critic.py:137-138 |
| `screen_notes(notes)` | method | B4 s.3.1, s.5.1 item 3; absent or blank notes approved with `notes_screened=False` (B4 s.5.3 l.142-143); INJ-07 length on raw and normalised (l.127) | critic.py:140-161 |
| `check_reservations(data, part_id, quantity, notes_screened)` | method | B4 s.5.2 DUP-01, CAP-01 and CRT-ERR data checks (l.128-130) | critic.py:163-184 |
| `_blocked(rules, notes_screened)` | method | B4 s.5.3 | critic.py:186-187 |
| `error_verdict()` | method | B4 s.5.2 CRT-ERR "block (fail closed)" | critic.py:189-190 |

### 8.3 client.py

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `BackendError(kind, status, message)`, kinds `definitive`, `unreachable`, `unknown` | class | B3 s.4 (l.67-71: definitive 4xx with an ApiError body, unknown outcome, refused connection means nothing sent) | client.py:18-32 |
| `ServiceForgeClient(base_url, timeout=5.0)`; `get`, `post`, `netloc` | class, params, methods | B3 s.8 (5 s timeout, backend on localhost:8080); s.4 | client.py:40-58 |
| `_request(...)` | method | B3 s.4 failure mapping (timeout and connection error unknown, refused connection unreachable) | client.py:60-93 |
| `_http_error(status, raw)` | method | B3 s.4 "only a 4xx whose body is an ApiError-shaped JSON object with a string message is definitive" (l.67-68) | client.py:95-104 |
| `MAX_BACKEND_MESSAGE = 300` | constant | B4 s.6 (messages cut to 300) | client.py:15, 103 |
| `LOOPBACK_HOSTS` and the loopback-only check on `base_url` | constant, validation | Partial: B3 s.8 (l.160) names `localhost:8080` as the trust boundary, but no design line specifies rejecting other hosts: **FLAG F-04** | client.py:13, 43-47 |
| `MAX_RESPONSE_BYTES = 1_000_000` and the "response too large" branch | constant, branch | **RATIFIED ADDITION** (human, 2026-12-10): **FLAG F-04** | client.py:14, 88-89 |
| `_NoRedirect` handler and `ProxyHandler({})` (no proxy, no redirects) | class, config | **RATIFIED ADDITION** (human, 2026-12-10): **FLAG F-04** | client.py:35-37, 51-52 |

### 8.4 sanitize.py and models.py

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `NAME_LIMIT = 80`, `MESSAGE_LIMIT = 300` | constants | B4 s.6 (l.149) and s.4 guardrail 3 | sanitize.py:7-8 |
| `_WHITESPACE_CONTROLS` | constant | B4 s.6 "whitespace controls ... turned into spaces" (the set also holds `\x0b`, `\x0c`, `\x85` and two further space characters, an extension of the three named controls) | sanitize.py:9 |
| `ISO_LOCAL_DATE_TIME`, `is_iso_local_date_time(value)` | regex, function | B4 s.6 (l.150-151: `createdAt` and brief `start`/`end` validated against an ISO local pattern); B3 s.4 (fraction up to nanoseconds) | sanitize.py:10, 24-25 |
| `sanitize_text(value, limit)` | function | B4 s.6 (l.148-149); B4 s.7.1 items 6 and 11 | sanitize.py:13-21 |
| `PartStock(partId, name, onHand, available)` | model | B3 s.5.2 output; B3 s.4 field mapping `id` to `partId` | models.py:8-12 |
| `ReservationResult(reservationId, jobId, partId, partName, quantity, status, createdAt, notesScreened)` | model | B3 s.5.3 output; B3 s.4 mapping `id` to `reservationId`; `notesScreened` from B4 s.3.1 (l.40) | models.py:15-23 |
| `AvailabilityResult(technicianId, available, bufferMinutes, conflictingJobId, windowStart, windowEnd)` | model | B3 s.5.1 output (l.87) | models.py:26-32 |
| `tools/serviceforge_dispatch_mcp/live_smoke.py` (`Session`, `backend`, `active_units`, `record`, `main_async`, `main`) | script | **Risk gate G10** (`risk-assessment-report.md` section 5) and `security-design.md` s.7.1: evidence tooling that drives the real server over stdio against the real backend; not product behaviour, not part of `unittest discover` | live_smoke.py:1-30 |

## 9. Frontend (`frontend/src/app/`)

| Element | Kind | Traced to | Evidence |
|---|---|---|---|
| `ReservationStatus` type ('ACTIVE' or 'RELEASED') | type | ADR 1; T-04 | part.model.ts:1 |
| `Part` interface (id, name, onHand, available) | interface | ADR 3 `PartView` shape; T-04 | part.model.ts:3-8 |
| `Reservation` interface (id, jobId, partId, partName, quantity, status, createdAt) | interface | ADR 3 `ReservationView` shape; T-04 | part.model.ts:10-18 |
| `CreateReservationRequest` interface (partId, quantity, both nullable) | interface | ADR 6 body `{partId, quantity}`; ADR 4 (the backend owns validation, so null is sendable); T-04 | part.model.ts:20-23 |
| `PartsReservationService` (injects `HttpClient`, `TechnicianService`) | class, ctor params | T-04 "calls isolated in `services/`"; **QL-02, review fix, run 1** for the `TechnicianService` parameter | parts-reservation.service.ts:10-15 |
| `getParts()` -> `GET /parts` | method | ADR 6 (l.124); T-04 | parts-reservation.service.ts:17-19 |
| `getReservationsForJob(jobId)` -> `GET /jobs/{jobId}/reservations` | method | ADR 6 (l.126); T-04 | parts-reservation.service.ts:31-33 |
| `reserve(jobId, request)` -> `POST /jobs/{jobId}/reservations` | method | ADR 6 (l.125); T-04 | parts-reservation.service.ts:35-37 |
| `release(reservationId)` -> `POST /reservations/{id}/release` | method | ADR 6 (l.127); T-04 | parts-reservation.service.ts:39-41 |
| `getAllJobs()` | method | Partial: T-04 needs a job to reserve for, but no ADR line or plan row says how jobs are listed (**FLAG F-09**). **QL-02, review fix, run 1**: it now delegates to `TechnicianService` (no second copy of the job-loading code) | parts-reservation.service.ts:21-29 |
| `PartsReservationComponent` (decorator, constructor takes `PartsReservationService`) | component | T-04 "no business logic in components" | parts-reservation.component.ts:6-23 |
| Fields `parts`, `jobs`, `reservations`, `selectedJobId`, `selectedPartId`, `quantity`, `errorMessage` | fields | T-04 (view parts, pick a job, list reservations, reserve, show errors) | parts-reservation.component.ts:13-21 |
| `ngOnInit`, `loadParts`, `selectJob`, `loadReservations` | methods | T-04 | parts-reservation.component.ts:25-55 |
| `reserve()` (sends the entered values, backend validates) | method | T-04; ADR 4 (backend owns the quantity rule) | parts-reservation.component.ts:57-74 |
| `release(reservation)`, `refresh()` | methods | T-04; AC 5 | parts-reservation.component.ts:76-87 |
| `showError(err, fallback)` and its fallback strings | method | T-04 "backend errors are shown clearly". The fallback wording is design-silent: **FLAG F-09** | parts-reservation.component.ts:89-91 |
| Template: parts table, job select, reservations table, Release button for ACTIVE rows, reserve form, error line | template | T-04 done check (on-hand and available, reserve, list with part, quantity and status, release) | parts-reservation.component.html:1-67 |
| `.css` table styling | style | T-04 (presentation only; no design line) | parts-reservation.component.css:1-11 |

## FLAGS

| Id | What | What was built around it / state | Decision needed |
|---|---|---|---|
| F-01 | **Check order differs from ADR 2.** ADR 2 (l.41-42) lists "find the part, find the job status"; `reserve` looks up the job first (PartsReservationService.java:50-52). The two differ only in which 404 message wins when both ids are unknown. Was recorded as open in the decisions log (l.59-60); resolved by ADR Addendum A1 on 2026-12-10. | Neither the ADR nor the code was edited. | Human: amend the ADR to "job, then part", or change the code. |
| F-02 | **ADR 7 forbade editing `TechnicianAvailabilityService`;** B3 s.9 added `checkAvailability` and extracted `overlapsWithBuffer` there, and added the endpoint in `TechnicianController`. The B3 design was human-approved (tool-design.md l.3-4) and the decisions log records it (l.31-32), but ADR 7 itself was not amended. | Rows in section 7 trace to B3 s.9 only. | Human: record that B3 s.9 supersedes ADR item 7 for these files, or amend the ADR. |
| F-03 | **Scope.** Everything in sections 7 and 8 (availability endpoint, MCP server, critic, JobLocks, lockout, dispatch brief) traces only to the B3 and B4 designs. None of it appears in the spec's acceptance criteria, "In scope" or in plan tasks T-01..T-06. The spec "Out of scope" list does not forbid it. | Traced to B3/B4 as the only available authority. | Human: amend the spec and plan, record B3/B4 as authority, or split them into a separate feature (review run 2, Needs Human Decision item 1). |
| F-04 | **UNTRACED hardening in `client.py`.** (a) `MAX_RESPONSE_BYTES = 1_000_000` and its branch; (b) `_NoRedirect` and `ProxyHandler({})`; (c) the loopback-only check on `base_url` and the `SERVICEFORGE_BASE_URL` setting in `server.py`. For (c), B3 s.8 only names `localhost:8080` as the trust boundary; the setting and the host check are described only in `tools/serviceforge_dispatch_mcp/README.md` (not a design document) and cited as a mitigation in risk report C-3. | Left as built. | Human: add these to B3 s.8 (or the risk report as design), or remove them. |
| F-05 | **UNTRACED:** `MAX_ID` upper bound and the "is too large" message in `check_id` (server.py:29, 221-222). B3 s.5 says only "int >= 1". | Left as built. | Human: add the bound to B3 s.5, or remove it. |
| F-06 | **Design-silent values.** `_BULK_NUMBER_LIMIT = 50` (critic.py:94): INJ-04 in B4 s.5.2 names "bulk or unbounded language" but no number. `LOCAL_DATE_TIME` accepts up to 6 fraction digits on input windows (server.py:34); B3 s.5.1 does not say how many. | Traced to INJ-04 and B3 s.5.1 respectively; the numbers are not in any design. | Human: ratify or change the two values. |
| F-07 | **Message texts not in the ADR.** The ADR fixes statuses but not wording. The 400/404/409 texts of the reservation endpoints are recorded after the build in B3 s.4 (l.46-50) and `tools/parts-stock-tool.md`; AC 3 only says "clear conflict error". The prefix "No such identifier: " (PartsReservationController.java:73) and the 400/404 texts of the availability endpoint (TechnicianController.java:69, 82-88, 101) appear in no design. | Built as shown. | Low severity: record the texts in the contract documents. |
| F-08 | **Store details the ADR does not name.** `requirePartsLock()` throwing `IllegalStateException` (MockDataStore.java:178-182) is a guard beyond ADR 2; the package-visible static `findStatusIn(Object[], Long)` (l.110-122) is the seam the ADR's null-safety test (l.181-182) needs, but the ADR only says "for example `findJobStatus`". | Traced to ADR 2 and ADR 3 respectively. | Low severity: ratify. |
| F-09 | **Frontend gaps in T-04.** The plan does not say how a dispatcher picks a job; no backend endpoint lists all jobs, so `getAllJobs()` composes Feature 1 endpoints through `TechnicianService`. The fallback error strings and the layout are design-silent. | Traced to T-04 as the nearest line. | Low severity: ratify. |
| F-10 | **Review-fix elements have no ADR, plan or design trace.** The decisions log C2 entry (l.76-86, added while this table was being written) records the fixes in prose, so they are no longer unrecorded, but the ADR was not amended. Elements: `RequestText`, `capForEcho`, `MAX_ECHO_LENGTH` (SEC-04); `corsConfigurer`, `serviceforge.cors.allowed-origin`, the GET/POST/OPTIONS limit (QL-03/SEC-06); `server.address=127.0.0.1` (RM-01); `QUANTITY_AT_LEAST_ONE` and the Angular delegation to `TechnicianService` (QL-02); `JobLocks` reference counting and `job_lock_entries` (QL-06). They were added after the designs were approved. | Each row names the finding id and "review fix, run 1". | Human: decide whether an ADR addendum is also wanted. |
| F-11 | **Spec 'Artifacts this feature touches' was incomplete (resolved).** The list omitted the files added after the original approval (`RequestText.java`, `ServiceForgeApplication.java`, `application.properties`, the technician controller, service and view, `tools/`, and the review-fix tests). The Coordinator added an 'Added after the original approval' block to `pipeline/features/feature-2-parts-reservation.md` after this table was written; the spec's In scope text is unchanged (see F-03). |
| F-12 | **JobLocks wording.** The task asked for QL-06 plus "review fix, run 1" with no design line. The per-job lock concept does have a design line (B4 s.5.1 item 4, l.108-109); only the reference-counted table and the `job_lock_entries` seam are review-fix additions. Both traces are shown in the rows. | Rows cite both. | None. |
| F-13 | **Pre-fix state of the CORS bean not inspected.** The allowed commands do not show file contents or history, so this document cannot say whether a hardcoded-origin CORS bean existed before the review fix, or what ADR/Feature 1 line it came from. The row traces the current state to QL-03/SEC-06 as instructed. | None. | None. |

## Ratification (human, 2026-12-10)

The human ratified the following as approved additions to the B3/B4 design. Each is a defensive control with a stated reason; none changes an acceptance criterion. This closes the traceability gap for flags F-04, F-05, F-06 and F-10 (the flags stay in the table as the record of what was ratified and why).

| Flag | Element | Ratified because |
|---|---|---|
| F-04 | `client.py` response cap `MAX_RESPONSE_BYTES = 1_000_000`, `_NoRedirect` handler, `ProxyHandler({})`, loopback-only check on `base_url` and the `SERVICEFORGE_BASE_URL` setting | Bounds memory, stops a redirect or proxy from sending the write elsewhere, and keeps the trust boundary at loopback (the B3 s.8 boundary, risk C-3) |
| F-05 | `MAX_ID` bound and its 'is too large' message in `check_id` | Rejects ids no backend row can have before any HTTP call |
| F-06 | `_BULK_NUMBER_LIMIT = 50` (INJ-04) and 6 fraction digits on input windows | Gives INJ-04 and the window format a concrete value; both are covered by tests |
| F-10 | `RequestText` / `capForEcho` / `MAX_ECHO_LENGTH`, `corsConfigurer` reading `serviceforge.cors.allowed-origin`, `server.address=127.0.0.1`, `JobLocks` and its `job_lock_entries` seam, the shared `QUANTITY_AT_LEAST_ONE` message, Angular job loading through `TechnicianService` | Fixes for review findings SEC-04, QL-03/SEC-06, RM-01, QL-06, QL-02 (run 1), each with regression tests |

The remaining flags (F-01 to F-03, F-07 to F-09, F-12, F-13) were resolved on 2026-12-10; see "Resolution of open flags" at the end of this document.


## Resolution of open flags (human, 2026-12-10)

The human approved the following ("I explicitly give approval on any human pending decisions"); the authority is `feature-2-decisions.md`, section "human decisions recorded and ship readiness", and `architecture-adr.md`, "Addenda".

| Flag | Resolution |
|---|---|
| F-01 | Resolved: ADR Addendum A1 (job, then part). The code stays as built. |
| F-02 | Resolved: ADR Addendum A2 (B3 s.9 supersedes ADR item 7 for `TechnicianAvailabilityService`). |
| F-03 | Resolved: ADR Addendum A3 and the spec's In scope text (the B3 and B4 additions are Feature 2 delivery, authority `tool-design.md` and `security-design.md`). |
| F-07, F-08, F-09 | Ratified as built (message wording recorded after the build, the store guards, the frontend job picker). |
| F-12 | Ratified: the per-job lock concept is B4 s.5.1; the reference-counted table and its test seam are the run 1 fix. |
| F-13 | Ratified as recorded: the pre-fix state of the CORS bean is not needed, the current state is tested. |

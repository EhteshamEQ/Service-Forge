# Parts-stock tool contract (B3)

Exact interface for the stock-check and reservation pair exposed by the ServiceForge Dispatcher MCP server
(`tools/serviceforge_dispatch_mcp`). Rationale and boundaries: `pipeline/feature-2-parts-reservation/tool-design.md`. Payloads
mirror real backend responses (`PartsReservationController`; seeded part 4 = "Refrigerant R-410A canister", on
hand 1; job 2 is a booked, SCHEDULED job).

Conventions: ids are positive integers. Failures are MCP tool errors (`isError: true`) with one sentence:
`<tool> failed (HTTP <status>): <backend message>. <fixed hint>`. The backend message is passed on after sanitising (control and zero-width characters removed) and a 300-character cap (B4).
Fixed hints (chosen by the request, never by parsing backend text; the one exception is the `reserve_part_for_job` 404,
which carries both a job and a part id, so its hint is chosen by the backend message prefix `No part with id` /
`No job with id` and falls back to the dispatch-brief hint, see `tool-design.md`): 400 "Fix the input and retry."; 404 for a
part "Check the part id against serviceforge://catalog/parts.", for a job or technician "Check the id against the
dispatch brief."; 409 "Do not retry unchanged; check get_part_stock for stock or the dispatch brief for the job's
status." The server never returns stack traces, never retries a `POST`, never logs request bodies. Backend `id` is
exposed as `partId` / `reservationId`.

Universal failures (every tool):

| Case | Tool error |
|---|---|
| Connection refused or > 5 s | `ServiceForge at localhost:8080 did not respond; is mvn spring-boot:run up?` |
| 5xx, non-JSON body, unexpected shape | `ServiceForge returned an unexpected response (HTTP <code>); retry later or check the backend log.` |

## `get_part_stock` (read-only)

Use when the dispatcher asks whether a part can be committed to a job. Input is a numeric part id; resolve a name
from `serviceforge://catalog/parts` first.

```json
{ "type": "object",
  "properties": { "partId": { "type": "integer", "minimum": 1 } },
  "required": ["partId"], "additionalProperties": false }
```

Output (backend `GET /api/parts/{partId}` -> 200):

```json
{ "partId": 4, "name": "Refrigerant R-410A canister", "onHand": 1, "available": 1 }
```

`available` = `onHand` minus active reservations.

| Case | Backend | Tool error |
|---|---|---|
| `partId` missing, non-integer or < 1 | not called | `partId must be a whole number of at least 1` |
| Unknown part | 404 `No part with id 9` | `get_part_stock failed (HTTP 404): No part with id 9. Check the part id against serviceforge://catalog/parts.` |

## `reserve_part_for_job` (the only write)

Use only after `get_part_stock` shows enough availability and the human dispatcher has explicitly confirmed this
exact job, part and quantity. Creates an ACTIVE reservation. Annotations: destructive, non-idempotent, not
read-only, closed-world. No retry; there is no idempotency key (approved Feature 2 decision).

```json
{ "type": "object",
  "properties": {
    "jobId":    { "type": "integer", "minimum": 1 },
    "partId":   { "type": "integer", "minimum": 1 },
    "quantity": { "type": "integer", "minimum": 1 } },
  "required": ["jobId", "partId", "quantity"], "additionalProperties": false }
```

Output (backend `POST /api/jobs/{jobId}/reservations` with `{"partId":4,"quantity":1}` -> 201):

```json
{ "reservationId": 1, "jobId": 2, "partId": 4, "partName": "Refrigerant R-410A canister",
  "quantity": 1, "status": "ACTIVE", "createdAt": "2026-12-09T10:15:30.123456" }
```

`createdAt` is an ISO local date-time with an optional fractional second.

Server-side safety limits (security controls, checked before any HTTP call, so over-limit requests make no backend call):
`quantity` <= `SERVICEFORGE_MAX_RESERVE_QUANTITY` (default 5) per call; at most `SERVICEFORGE_MAX_SESSION_UNITS`
(default 10) units spent per server process. The budget is taken atomically under a lock **before** the POST, refunded
only on a definitive 400/404/409 or a refused connection (nothing was sent), and stays spent after a 201 or any unknown outcome. It is per process and resets on restart.

The three tested error cases (stub-backend tests; the 409 "not booked" case cannot be produced live because no
cancel endpoint exists):

| Case | Trigger | Backend | Tool error |
|---|---|---|---|
| 400 invalid input | `quantity` 0, negative, fractional or missing; id < 1 | rejected at the boundary; backend 400 text is `quantity must be a whole number of at least 1` | `quantity must be a whole number of at least 1` (boundary) / `reserve_part_for_job failed (HTTP 400): <backend message>. Fix the input and retry.` |
| 404 not found | unknown `jobId` or `partId` | `No job with id 99` / `No part with id 9` | `reserve_part_for_job failed (HTTP 404): No job with id 99. Check the id against the dispatch brief.` (part 404 uses the catalog hint) |
| 409 conflict | quantity exceeds available, or job not SCHEDULED | `Only 1 of 'Refrigerant R-410A canister' available; requested 2` / `Job 5 is not booked (status CANCELLED); parts can only be reserved for booked jobs` | `reserve_part_for_job failed (HTTP 409): Only 1 of 'Refrigerant R-410A canister' available; requested 2. Do not retry unchanged; check get_part_stock for stock or the dispatch brief for the job's status.` |
| Over limit | `quantity` > per-call cap or session budget exhausted | none (no HTTP call) | `reserve_part_for_job failed (limit): quantity 8 exceeds the per-call maximum of 5 (SERVICEFORGE_MAX_RESERVE_QUANTITY).` |
| Unknown outcome | timeout or connection error after the request was sent, 5xx, unparsable body | unknown | `reserve_part_for_job outcome unknown (timeout); the reservation may have been created. Check the dispatch brief before retrying.` (units stay spent) |

Definitive failures (400/404/409) never change inventory (Feature 2 guarantee). An unknown-outcome failure may have
committed a reservation; it is never retried automatically.

## `get_technician_availability` (read-only, supporting)

Use when the dispatcher asks whether a technician can take work in a window. Applies the 45-minute travel buffer;
the backend computes it and this server only echoes `bufferMinutes`.

```json
{ "type": "object",
  "properties": {
    "technicianId": { "type": "integer", "minimum": 1 },
    "windowStart":  { "type": "string", "description": "ISO-8601 local date-time, e.g. 2026-12-09T14:00" },
    "windowEnd":    { "type": "string", "description": "ISO-8601 local date-time, after windowStart" },
    "excludeJobId": { "type": "integer", "minimum": 1, "description": "Ignore this existing job when checking" } },
  "required": ["technicianId", "windowStart", "windowEnd"], "additionalProperties": false }
```

Output (backend `GET /api/technicians/{id}/availability?start=&end=[&excludeJobId=]` -> 200):

```json
{ "technicianId": 1, "available": false, "bufferMinutes": 45, "conflictingJobId": 2,
  "windowStart": "2026-12-09T15:30", "windowEnd": "2026-12-09T16:30" }
```

| Case | Backend | Tool error |
|---|---|---|
| Bad id, unparsable time, or `windowEnd` <= `windowStart` | not called | names the field, e.g. `windowEnd must be after windowStart` |
| Unknown technician | 404 `No technician with id 7` | `get_technician_availability failed (HTTP 404): No technician with id 7. Check the id against the dispatch brief.` |

An `excludeJobId` that matches no job is ignored. Every job of the technician counts as a conflict regardless of
status (same rule as `bookJob`); with several conflicts the earliest-starting job id is reported.

## Resources and prompt

- `serviceforge://catalog/parts` -> `[{"partId":1,"name":"Compressor capacitor","onHand":10}, ...]`
- `serviceforge://session/dispatch-brief` -> best-effort snapshot: `{date, generatedAt, technicians: [{technicianId,
  name}], jobs: [...], truncated}` with today's SCHEDULED jobs starting at or after 12:00, active reservations (max 5
  per job), no customer names, under 2048 bytes (jobs dropped from the end with `truncated: true`, technicians never
  dropped). If any backend call fails the read fails; no partial brief is returned.
- Prompt `prep-job-dispatch(jobId)` -> brief, availability of every listed technician for the job's window with
  `excludeJobId`, part stock, then explicit human confirmation before any reservation.

## B4 amendment: reservation critic and guardrails (design: `pipeline/feature-2-parts-reservation/security-design.md`)

`reserve_part_for_job` gains one **optional** input and one output flag. Everything else above is unchanged, and the server still exposes exactly
3 tools, 2 resources and 1 prompt.

| Change | Detail |
|---|---|
| Input `jobNotes` (string, optional) | The job's notes or customer text exactly as shown to the agent, unmodified. Untrusted data: screened, never obeyed, never echoed, logged, stored or sent to the backend. Max 500 characters (enforced in code) |
| Output `notesScreened` (boolean) | `true` only if notes were supplied and screened; `false` when none were supplied (the agent must tell the dispatcher) |

Order of checks (cheap in-memory checks first, network last; a block at any step costs no budget and makes no write):

1. Boundary validation of ids and quantity. 2. Read-only profile. 3. Critic lockout. 4. Per-call cap. 5. Process-budget peek.
6. Notes screen (INJ-01..07). 7. Per-job lock, then the critic's single read of `GET /api/jobs/{jobId}/reservations` and the DUP-01 / CAP-01 checks.
8. Budget take (atomic), POST, release the lock. Steps 7-8 run as one cancellation-shielded unit.

Critic and guardrail outcomes (all `isError: true`, none contain note text):

| Case | Tool error |
|---|---|
| Rule fired (INJ-01..07, DUP-01, CAP-01) | `reserve_part_for_job blocked by the reservation critic [RULE-ID, ...]: <fixed description>. No reservation was made. Ask a human dispatcher to review.` |
| Critic could not verify (read failed, timed out, malformed body, critic exception) | same text with `[CRT-ERR]` and a reason such as `(ServiceForge at localhost:8080 did not respond; is mvn spring-boot:run up?)`; **fail closed**, does not count toward the lockout |
| Unknown job | `reserve_part_for_job failed (HTTP 404): No job with id 99. Check the id against the dispatch brief.` (passed through from the critic's read, not a critic finding) |
| Read-only profile | `reserve_part_for_job refused: this server is read-only (SERVICEFORGE_READ_ONLY). Ask a human to use a write-enabled dispatcher profile.` |
| Lockout after 3 critic blocks | `reserve_part_for_job refused: 3 reservation requests were blocked by the critic in this session, so writes are locked until a human restarts the server.` |

New environment variables: `SERVICEFORGE_MAX_UNITS_PER_JOB` (default 5, CAP-01), `SERVICEFORGE_MAX_CRITIC_BLOCKS` (default 3),
`SERVICEFORGE_READ_ONLY` (unset/empty/false/0/no/off = writable; any other value = read-only).
All backend-originated strings in outputs (part and technician names, backend messages) are stripped of control, zero-width and bidi characters and
length-capped; `createdAt` and `status` are validated. The prompt `prep-job-dispatch` now tells the agent to pass notes verbatim and to report a
block instead of retrying with changed wording.

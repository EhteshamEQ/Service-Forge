# Feature 2 — Decision Log

Decisions made while building Feature 2 (Parts Reservation) that later features may need to
retrieve. Source of truth: `pipeline/feature2/architecture-adr.md`. Approved by a human at the
design gate; verified by `pipeline/feature2/verification-report.md`.

## Decision: available quantity is derived, not stored
Available = on-hand minus ACTIVE reservation quantities, computed on every read. Release only
flips status to RELEASED, so stock cannot be restored twice. On-hand is never changed by
reserve or release.

## Decision: one lock around check and write
Reserve and release run inside a single lock in `MockDataStore` (`withPartsLock`); responses are
immutable views built inside the lock. Single application process only; multi-instance or
persistent deployment needs a new decision.

## Decision: behaviours the spec left open (human-accepted defaults)
- Duplicate submissions accepted as-is; no request ID, no idempotency.
- Reserving for a job that is not booked (not SCHEDULED) returns 409.
- Repeating a release returns 200 with no state change.
- List and release allowed for any existing job; only reserve requires a booked job.
  Cancelling a job does not release its reservations.
- Feature 1's unlocked job list is not hardened; Feature 2 uses a read-only copy-based
  `findJobStatus`.

## Decision: dispatcher MCP tool boundary (Session B3)
Source of truth: `pipeline/feature2/tool-design.md` (three design-review rounds, Ready), contract in
`tools/parts-stock-tool.md`, code in `tools/serviceforge_dispatch_mcp/`.
- The MCP server is a client of the backend: three tools (two reads, one write), two read-only resources, one prompt,
  stdio only. It never recomputes the 45-minute buffer; the backend does, via the additive read endpoint
  `GET /api/technicians/{id}/availability` (same overlap rule as `bookJob`).
- Parts are identified by the existing numeric `partId` (no SKU field added); technician skill matching is dropped
  because no skills exist in the model.
- `reserve_part_for_job` is guarded by server-side limits (default 5 units per call, 10 units per server process,
  taken atomically before the POST) and is never retried; a timeout after sending is reported as an unknown outcome.
  The host must prompt the human before calling it. Per-reservation judgment and any global quota belong to B4.

## Feature 1 dependency
The 45-minute travel buffer (`pipeline/decisions/feature-1-decisions.md`) is unchanged.

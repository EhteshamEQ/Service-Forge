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

## Decision: reservation critic and guardrails for the MCP write (Session B4)
Source of truth: `pipeline/feature2/security-design.md` (three design-review rounds, Ready), rule `pipeline/rules/job-notes-injection-guardrail.md`, risk and go/no-go
`pipeline/feature2/risk-assessment-report.md`, code `tools/serviceforge_dispatch_mcp/.../critic.py`.
- Job notes enter only through an optional `jobNotes` argument (no backend notes field exists). They are screened best-effort (INJ-01..06) and deterministically for length and hidden
  characters (INJ-07), never echoed, stored, logged or sent to the backend. Omission is a known bypass; production must store notes on the job and read them server-side.
- The critic is deterministic and fail-closed: it re-reads the job's reservations (one GET) and blocks duplicates (DUP-01) and per-job overflow (CAP-01, default 5 units) under an
  in-process per-job lock, so parallel calls cannot both pass. Stock stays the backend's job (no STK rule). A block costs no budget and makes no write; three blocks lock writes
  until restart. A read-only profile (`SERVICEFORGE_READ_ONLY`) refuses writes.
- Human confirmation stays a separate, host-side gate. Token ceilings (soft 12,000 / hard 15,000 cumulative input tokens, 16 calls) are host-side and not built.
- Verdict: conditional GO for the mock/training environment, NO-GO for production (see the risk report).

## Feature 1 dependency
The 45-minute travel buffer (`pipeline/decisions/feature-1-decisions.md`) is unchanged.

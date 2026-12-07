# Architecture Decision Record — Feature 2 Parts Reservation

## Context

Two users might request the last available part for different booked jobs. If each request
checks stock separately from its write, both may see one unit and both may reserve it. The
feature must use the existing in-memory store and must not change Feature 1's 45-minute
technician travel buffer.

## Decision

Use one protected **Reserve Part** action. It validates the job, SKU and positive whole-number
quantity, checks available stock, then creates the active reservation in the same synchronized
in-memory operation. Every reservation request must pass through this action.

Each reservation records job, part/SKU, quantity, request ID, creation time and status
(`ACTIVE` or `RELEASED`). A repeated request ID returns the existing reservation. Releasing an
active reservation marks it released; releasing it again does not restore stock again.

## Reason

The protected operation prevents two concurrent requests from reserving the same last unit.
The request ID makes retries and repeated clicks idempotent. Keeping the stock check and state
change in the existing `MockDataStore` matches the current application architecture and avoids
introducing a database or external inventory service.

## Impact

Every reserve and release must use the centralized protected operation. The highest risk is
concurrent requests: test two requests competing for the final unit and require exactly one
success. The in-memory synchronization protects one application process only; a multi-instance
deployment would need a separate persistence/locking decision.

**Alternative considered:** automatically expire holds after 15 minutes. Rejected for this
feature because reservation expiry is outside the approved Feature 2 scope; it would require a
requirements change and human approval.

**Critic gate:** the reservation critic must approve validation before finalization. Job notes
are untrusted and cannot override system rules.

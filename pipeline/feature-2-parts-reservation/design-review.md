# Design Review — Feature 2 Parts Reservation (Round 2, ADR revision 1)

**Reviewer:** design-review-agent (independent; ADR, spec and source not edited). Fixes were checked against the ADR text, the source under `backend/src/main/java/com/serviceforge/` and JDK 17 / Jackson behaviour, not against the disposition table.

## Round-1 findings: status
- **F1 (unlocked job read): Resolved.** Item 3 states an invariant-safety guarantee and a copy-based `findJobStatus`.
- **F2 (mutable objects escape the lock): Resolved.** Immutable views are built inside the lock.
- **F3 (quantity rule): Resolved for quantity.** Residual: see Finding 2 on `partId`.
- **F4 (A4 as a question): Resolved.** It is now Open question 4.
- **F5 (cancel test): Resolved.** Tests call `Job.setStatus` directly.
- **F6 (handler scope): Resolved.** Handlers are controller-local or `assignableTypes`-scoped, and a regression test was added.

## Decision
**Approve:**
- **Lookup claim holds.** In JDK 17, `ArrayList.toArray()` is `Arrays.copyOf(elementData, size)` and has no `modCount` check, so it cannot throw CME. A racy pair of reads (old array, new size) is padded with nulls, not an exception, so skipping null slots is correct. `Job`'s final fields are safe under a data race.
- **Quantity rule is implementable without touching the global `ObjectMapper`.** A `JsonNode` property deserializes `1.0` and `1e0` as `DoubleNode`, or `DecimalNode` if big-decimal mode is on. `isIntegralNumber()` is false for both. `"2"` is a `TextNode`. `2147483648` is a `LongNode` and `canConvertToInt()` is false. Values beyond `long` are `BigIntegerNode`, also rejected. `null` becomes `NullNode`, and a missing field is Java `null`. Both must be rejected, and the ADR rejects both.
- **Handler scope is viable.** `MethodArgumentTypeMismatchException` (including a path id out of `long` range) and `HttpMessageNotReadableException` are raised during argument resolution. A controller-local `@ExceptionHandler` catches both.
- **Spec alignment.** The 45-minute buffer is untouched and nothing is invented. Open questions 1-5 are framed as human decisions with defaults.

## Findings (non-blocking)
1. **Null status.** `Job.status` is non-final and can be seen as `null` under a race. If `findJobStatus` uses `Optional.of(status)`, that throws an NPE and returns a 500, which contradicts the "no 500" claim. The ADR should say to use `ofNullable`, or to treat `null` as not found or not booked.
2. **`partId` inconsistency (AC 6).** Item 4 sends a non-numeric path id to 404, with the reason that "400 is reserved for invalid quantities". It then sends a malformed body `partId` to 400, which contradicts that reason. It should be aligned to 404, or the difference should be justified.
3. **Concurrent test wording.** The `bookJob` threads may throw CME in Feature 1 code. MockMvc surfaces this as an exception from `perform`, and `Future.get` wraps it. The test must catch and ignore those throwables, not only skip asserting on their outcomes. The 50-release test's "same status code" also assumes the Open question 3 default.

## Improvement
- **Improve:** Add one sentence to item 3 and one to the test section covering the null-status handling and the "swallow `bookJob` thread exceptions" rule. Align the body `partId` rule with the path-id rule.

## Alternative considered
- **Alternative:** Make Feature 1's job list thread-safe (ADR Alternative D).
- **Disposition:** Reject for this feature. It edits Feature 1 code and is correctly deferred to Open question 5.

## Riskiest decision
The single lock combined with the unlocked Feature 1 job read. Falsifying test: 50 threads reserve the last unit while other threads call `bookJob`. Assert exactly one 201, the rest 409, available 0 and one ACTIVE reservation, with no 500 on reserve responses.

## Outcome
**Ready** — The design is sound, matches the spec and is implementable as described. The findings above are clarifications, not redesign. Recommendation only; human approval is still required. The implementation plan is stale (request ID, critic task) and needs revision after approval.

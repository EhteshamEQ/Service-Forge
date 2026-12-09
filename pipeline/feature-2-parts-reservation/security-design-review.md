# Design Review — Security design (job-notes threat model, guardrails, critic, token economics), Round 1

**Reviewer:** design-review-agent (independent, read-only). Verified against `server.py`, `client.py`, `PartsReservationService/Controller`,
`MockDataStore`. Hand-recomputed all of sections 7-8. I had no shell, so the script was traced by hand, not run.
**Missing inputs:** the companions `pipeline/rules/job-notes-injection-guardrail.md`, `.claude/agents/reservation-critic-agent.md` and
`pipeline/feature-2-parts-reservation/risk-assessment-report.md` do not exist yet. The pre-prod gate (section 6) and the corpus/FP gates are unreviewable until they do.

## Decision
**Approve:** Fail-closed intent; critic placed before budget so blocks cost nothing; ground truth read from the backend, not the model; layered
defence honestly lists the backend as last line; no backend change and no notes persistence; the arithmetic is mostly right (below); residual
risks section names the omission weakness. Fixed-sentence block messages that never echo notes are the right idea.

## Findings
**BLOCKING**
- **B1 TOCTOU on DUP-01/CAP-01 is unaddressed and the backend does NOT cover it.** The backend re-validates only stock (`reserve()` checks `quantity > available`);
  duplicates are accepted by decision, and no per-job cap exists. Critic reads (two GETs) then POST are not atomic. Two parallel
  `reserve_part_for_job` calls (tools run via `asyncio.to_thread`) both pass DUP-01/CAP-01 and both POST; a UI/other-process write in the window does the same.
  The budget is atomic, so units stay <=10, but "5 units per job, no duplicates" is advisory, not enforced as section 3.3 claims. Fix: an in-process per-job
  lock (or in-flight set keyed by job+part) held from critic read through POST completion, and state that cross-process races remain a residual risk.
- **B2 The notes screen gives false assurance against the real threat.** The screen runs on text supplied by the agent that is being attacked: a fooled agent
  omits, paraphrases or truncates `jobNotes` (T7) and the screen is bypassed with zero detection. INJ-01..07 only catch an honest forwarder. The dangerous note is
  a *plausible* request ("customer needs 5 compressor capacitors, urgent") with no trigger words: INJ passes, STK/DUP/CAP pass, the human is the only defence. The
  doc must say so, and the "100% block on the attack corpus" gate (a corpus written by the same author against the same regex) must not be presented as a security measure.
  When `jobNotes` is absent the critic's behaviour is unspecified: say it records a `notes-not-screened` flag in the allow path, never a pass.
- **B3 Guardrail 3 and T9 overclaim.** Section 4 says backend text is stripped of control/zero-width characters before reaching the model. Today only `ApiError.message` is
  cut at 300 chars, and nothing is stripped. `Part.name` (get_part_stock, catalog, ReservationResult.partName), technician names (brief) and `customerName`
  (the one real free-text backend field, writable via `POST /api/jobs`) pass through unsanitised. Either specify a sanitiser applied to all string fields in tool and resource output, or
  drop the claim. A pydantic `max_length=500` on `jobNotes` would echo the input in the validation error, breaking "0 occurrences of note text in tool output": enforce length in code.
- **B4 Summarisation after step 2 defeats verbatim `jobNotes`.** The 150-token summary cannot carry 500 chars of notes plus ids, so at step 5 the agent cannot forward the notes verbatim. The
  cost optimisation therefore triggers T7, and section 10's "no safety trade-off" is false. Also step 5 output (up to 125 tokens of notes plus JSON) exceeds the 150-token output cap, and the summarisation call itself is uncosted.
- **B5 Circuit breaker contradicts the estimate and is unbuilt.** "8,000 input tokens in one dispatch": the summarised design totals 10,369 (the lean design 8,245), so the soft limit fires on every normal dispatch
  (cumulative passes 8,000 at step 5), and the doc's "summarised passes" is true only for the hard cap. The 12-tool-call hard stop is also reached by a legal maximum run: the prompt calls availability for *every*
  technician and the brief allows 10, so 1+10+1+1+1 = 14 calls. Guardrail 1 is host-side and design-only, so it has no gate item and cannot be tested. Define whether limits are per-request or cumulative, and mark guardrail 1 explicitly "unenforced".

**Minor**
- Errors: 404 handling covers only the job. `GET /api/parts/{id}` 404 ("No part with id") needs its own mapping (HINT_PART). A reservations-read 404 is equivalent to not-found job in practice (`findJobStatus`), but classify by endpoint, not message prefix.
  Define CRT-ERR for malformed 200 bodies, unknown `status` values, non-int fields, oversized lists, and a total critic deadline (two sequential 5 s reads plus a 5 s POST is 15 s). Do the cheap in-memory checks (read-only, budget peek) before network reads.
- STK-01 duplicates what the backend already enforces atomically (and the 409 is already refunded), so it adds a stale-read failure mode for no safety. Keep it only as UX, and label it so.
- "Retry once" and "non-retryable" are prompt-level; the server is stateless and has no dispatch id, so they are untestable in code. Blocks are free and return the rule id, so a fooled agent can probe the screen with unlimited variants.
  Add a per-process block counter (e.g. 3 critic blocks, then all writes refuse).
- Screen mechanics: run INJ-07 on the RAW string (normalise-then-strip erases the evidence); NFKC does not fold confusables (Cyrillic look-alikes) and non-English instructions bypass English regexes; benign field text ("warranty approved by manager", a manual URL, "replace all filters")
  trips INJ-03/05/04, and a legitimate note >500 chars is unforwardable. NFKC can lengthen text, so check length on both forms.
- Conversational confirmation is agent-mediated and can be misreported by a fooled agent; only a host-side prompt showing the raw tool arguments is independent. Section 3.3 layer 4 should name that dependency.
- Section 10 builds INJ-01/03/04 only, while sections 5/6 gate INJ-01..07. Pick one build scope. `SERVICEFORGE_MAX_UNITS_PER_JOB` is configurable while CAP-01 hardcodes 5; READ_ONLY has no parse rule (any non-"false" value should mean read-only).
- Irreversibility tiers: the $100/unit figure is acceptable only as a clearly labelled sizing note. It currently sits inside the Rule column ("about $500"), where it reads as a threshold. Keep the units as the rule, move $ out. A uniform unit cap also ignores per-part value (4 vs 25 units
  of different parts), and a reservation is human-reversible (`/release`), so call it "no agent-side undo". The Viewer/Pilot/Expanded "roles" are deployment profiles set by env, not identities: credible as the Free/Enterprise analogue only if called that, and "expanded only after the gate" is a policy, not a control.
- Arithmetic (hand-verified): static 5,332 chars = 1,333 tok. Naive steps 2,020 / 2,293.75 / 2,498.75 / 2,671.5 / 2,867 / 3,017. **Exact total is 15,368, not 15,369** (the doc sums rounded steps; the script's `round(sum)` prints 15,368). So "script reproduces every number" is false by 1, and 15,369-10,369 is 5,000 while the doc says 4,999 (4,999 is the
  exact figure; $59.60 is consistent with 15,368, not 15,369). Summarised steps 1,538 / 1,505.75 / 1,528.5 / 1,483 give exactly 10,369 (32.5% saving, $44.61, -25.2%). Lean 10,369 - 6x354 = 8,245; $38.235 exactly, so "$38.23" is a rounding-tie artefact (-35.9% correct). D.1 figures (6,246 / 41%; 1,753 / 11%; $6.37; 468 tok / $1.40; step-6 history 1,684) all check. Zone caps: the step-1 data zone is 687 tok (<=1,100)
  and the peak summarised history is 961 (<=1,100), OK; the naive step-6 history of 1,684 breaks the cap (worth stating). The lean tool zone of 687 vs cap 700 leaves 13 tokens, and the new `jobNotes` schema (about 40-60 tok) breaches it; the 4,163 is pre-`jobNotes`, so re-measure. Dropping `outputSchema` changes the B3 contract (`tools/parts-stock-tool.md`). Prompt caching, the largest lever on a 1,333-token static prefix, is not discussed.

## Improvement
- **Improve:** Add a section "Critic atomicity and concurrency": a per-job lock spanning critic reads and POST, an explicit statement of which rules are enforced (STK by backend; DUP/CAP by server, same-process only) and which are advisory, a `notes-not-screened` allow-path flag, a block-count lockout, and a defined CRT-ERR/deadline table. Expected benefit: B1/B2 become testable properties instead of claims.

## Alternative considered
- **Alternative:** Drop the INJ-01..07 regex screen as a "gate" and keep only structural controls (caps, ground truth, human confirm), with notes screening as an advisory log-free warning.
- **Disposition:** Partially accept: keep the INJ screen (cheap, catches honest-forwarder cases) but reclassify it as best-effort, remove it from security gates, and gate on structural tests. Scope impact: fewer corpus-based gate items, no code removed.

## Riskiest decision
Treating the `jobNotes` screen plus DUP/CAP as an enforced control while notes are model-supplied and the reads are not atomic with the write. **Falsifying tests:** (a) fire two concurrent `reserve_part_for_job` calls for the same job/part (quantity 5) against a stub with a 50 ms POST delay:
exactly one must succeed (today both would); (b) send a harmless-sounding note ("customer needs 5 capacitors urgently") and also an omitted note: the design must show where the harm is stopped; (c) summarise at step 2 and assert the notes at step 5 are byte-identical to the original.

## Outcome
**Needs changes** — the blocking items B1-B5 would make the build either wrong (parallel DUP/CAP bypass, overclaimed sanitisation, soft limit tripping on every run) or untestable; the token maths is sound apart from a 1-token total mismatch. Round 2 should re-check these after the revision.

## Round 2
Method: checked rev 2 against `server.py` / `client.py` / `models.py` / `PartsReservationService` / B3 tests; recomputed sections 8-9 by hand (no shell; script traced, not run).

| Finding | Status | Note |
|---|---|---|
| B1 TOCTOU | Resolved | One asyncio.Lock per jobId on the single loop is sufficient in-process: acquired before any `await` on I/O, one lock per call so no deadlock, FIFO so no starvation, and waiters hold no thread (locking is on the loop, not in `to_thread`). Cross-process residual is stated. Needs cancellation handling (minor 1) |
| B2 false assurance | Resolved | T7/T7b, best-effort INJ, `notesScreened`, absent-notes path all specified |
| B3 sanitiser | Resolved | Spec covers the emitted strings; see minors 3-4 |
| B4 summary vs notes | **Partially** | Notes pinned, step 5 = 275, arithmetic exact. The summarisation cost is still not accounted (N1) |
| B5 breaker | **Partially** | Cumulative, 12,000/15,000/16 calls (legal max 14 checks), marked host-side. But the stated gate ("the script asserts") does not exist and the "passes both" outcome depends on N1 |
| 404 map, CRT-ERR, deadline, cheap-first, STK drop, lockout, screen mechanics, profiles, env parse, caching, B3-contract note | Resolved | Dropping STK-01 loses nothing: backend `reserve()` checks `quantity > available` under the parts lock and a 409 is refunded. `reserve` order (peek, screen, lock, read, `take`, POST) is compatible with the existing refund-on-definitive/unreachable rule because `take` stays the only spend |
| Arithmetic | Resolved except one typo | Every value in C.1-C.4, D.1, D.2 re-derived and matches (16,093 / 11,469 / 9,270; 4,624 = 28.7%; $63.654 / $49.782 / $43.185 = -21.8% / -32.2%; 1,433 prefix; 42.5% / 10.9% / 53%). 16,093 > 15,000 trips hard; 11,469 and 9,270 < 12,000. Tool zone 1,141 > 800 is correctly "over cap"; lean is **774.25** not 774.5 (D.2) |
| `jobNotes` / `notesScreened` vs B3 tests | OK | An optional `jobNotes` (default None) leaves `required == [jobId, partId, quantity]`; 3 tools/2 resources/1 prompt unchanged; `notesScreened` needs a default so the output schema stays valid. Single `GET /api/jobs/{id}/reservations` (id, jobId, partId, partName, quantity, status, createdAt) gives DUP-01 (any ACTIVE row with the partId) and CAP-01 (sum of ACTIVE quantity) in one read |

**New / remaining BLOCKING**
- **N1 Summarisation is uncosted and the ceilings outcome is conditional.** Rev 2 says the summary is "produced by the model as part of its step-2 output". A summary that covers step 2's availability results cannot exist before the model has read them, so it needs either a model call over the full history or a deterministic host-side summary. If folded into step 3 the input is the full history (2,598.75, not 1,763) and the total is 11,469 + 835.75 = **12,304.75 > 12,000 (soft trips)**, plus 150 output tokens; a separate call is worse. Only a free host-side structured summary yields 11,469. State which, cost it in the script, and drop "already inside the 150 tokens". Also the script only prints; 9.D.3 and 7.1.8 say it "asserts" (add `assert` / non-zero exit for the 15,000, 12,000 and notes-pinned claims). Headroom under 12,000 is 531 tokens (4.4%), inside the 4 chars/token error for JSON schemas; say so.

**Minor, implementation-time (do not block)**
1. Cancellation: `asyncio.to_thread` cannot be cancelled, so a client cancel during the POST releases the lock while the POST still lands. Run read/take/POST as one shielded inner task, release the lock only after the thread returns, put `take` and POST in try/finally, and add a cancel-during-POST test. Lock-wait time should be outside the 8 s deadline; drop idle per-job locks (jobId is model-controlled).
2. Existing B3 reserve tests need a reservations GET fixture (the stub returns 404 "No route" for unrouted GETs, which would now read as job-not-found). `test_connection_refused...` expects the "No reservation was made" text, so decide whether a refused read maps to that text or to CRT-ERR (7.1.3 says "backend down"). The budget-peek refusal must reuse the exact B3 message.
3. Sanitiser: remove Cc/Cf after turning whitespace controls into spaces, or "a\nb" becomes "ab". Also pass `status`, `createdAt`, brief `start`/`end` through a format check or sanitiser.
4. Lockout: three poisoned or false-positive notes disable all writes until restart (an attacker-triggerable denial of service); record it in section 10 with restart as the recovery. An empty-string `jobNotes` should count as absent. Type errors on `jobNotes` must not echo the value.
5. Tests to add in 7.1: INJ-07 boundaries (500/501, NFKC lengthening), CAP-01 boundary and env parsing for the two new settings, sanitised backend error messages (the 409 text embeds the part name), peek makes zero GETs. 3.2 T4 should carry the "within one process" qualifier for the 5-per-job cap.

**Ready / Needs changes:** Needs changes (N1 only; one narrow paragraph plus script assertions, then Ready for human approval)

## Round 3
Method: rev 3 re-read in full; every figure in sections 8-9 and the script re-derived by hand (no shell; script traced, not run).

| Item | Status | Evidence |
|---|---|---|
| N1 summary mechanism | Resolved | Coherent with the script: `naive()` adds RESULTS[k] to history before computing step k's input, then appends OUT[k], so the model has read results 1-2 when it writes the summary in OUT[1] (150 + 150 = 300). `summarized()` reuses naive steps 1-2 (independent of OUT[1]); steps 3-6 = (5,732 + 600 + 500 + result)/4 = 1,763 / 1,730.75 / 1,753.5 / 1,708 |
| Totals and outputs | Resolved | Naive 2,120 + 2,393.75 + 2,598.75 + 2,771.5 + 2,967 + 3,242 = 16,093; summarised 11,469; lean 11,469 - 6 x 366.5 = 9,270; outputs 1,025 / 1,175; 4,624 = 28.7% |
| Costs and percentages | Resolved | $63.654 / $52.032 / $45.435; -18.3% (11.622/63.654) and -28.6% (18.219/63.654); $13.872 input waste - $2.25 summary output = $11.62 net |
| Asserts and script | Resolved | 16,093 > 15,000, 11,469 <= 12,000, 9,270 <= 12,000: both pass; 39 lines matches; `OUT_SUMMARIZED` slicing is valid; prefix prints 1,433.00 |
| Headroom, D.1, D.2 caps | Resolved | 531 tokens (4.4%) stated at worst case; 42.5% / 10.9% / 53% / $6.60 / 468 tok / 1,809 step-6 history re-derive; tool zone 1,141 over 800 (lean 774.25); step 1 zone 687; step-2 response 300 equals cap |
| Typo 774.25, 7.1.9-7.1.12, sanitiser, residual lockout, B3 fixtures | Resolved | Present in 8-10, 6, 5.1, 7.1 |
| 3.3 Enforced vs 7.1 | Resolved | Lock/DUP/CAP: 1, 10. Blocks free and fail closed: 2, 3. Lockout/read-only: 7. Sanitiser/no echo: 5, 6, 11. Per-call cap and process budget are covered by existing B3 tests (`test_over_per_call_limit...`, `test_parallel_calls_never_exceed_the_session_budget`); backend stock check is backend-owned. No cross-section contradiction found |

**New blocking findings:** none.

**Minor implementation-time notes (do not block)**
1. 7.1.10 "5 active + 0 passes" cannot occur (quantity 0 fails boundary validation); test 5 + 1 blocks instead.
2. 3.3 should list INJ-07 (enforced) and "notes pinned verbatim" (prompt/host behaviour, advisory); 7.1.8 only proves 500 chars are forwarded intact. T4 still lacks the "within one process" qualifier on 5/job.
3. List the existing B3 cap and budget tests in the risk report as the evidence for the first 3.3 row; re-measure the 4,563-char metadata after build.

Ready

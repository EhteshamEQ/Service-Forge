---
paths:
  - "docs/reviews/**"
---

# Review checklist (Session C2)

**Applies to:** any code review of generated or changed code before delivery: the `review-agent` stage, a human reviewer, or a PR review (`docs/reviews/`).

This is the project's code-review standard. `review-agent` reads it by path before it reads any code. Every item is a condition you can check on the code, a document or a result file,
never a goal. Cite `file:line` (or the file and heading) for every verdict. The source of truth for the story is the feature spec, not `qa-agent`'s results: re-derive each criterion from
the spec and the code, and treat `validation-results.md` as a claim to check, not as evidence.

## Verdicts

- **Pass:** you read the code path or file and it satisfies the condition. Say what you read.
- **Fail:** the condition is violated, or its evidence is missing where the project requires it, and no accepted-risk entry covers it. One **Blocking** Fail (see Severity) makes the report **No-Ship**.
- **Needs Human Decision:** the spec or design is silent or ambiguous, the gap is an accepted risk whose scope excludes this release target, or **only a human can close the gap** (an approval, acceptance or ratification that must be recorded by a person). Name the decision and the options. Never use it to avoid a Fail you can attribute to code or a document.
- **Ship** only with zero Blocking Fails. The review is a recommendation; the human owns the Ship call. The target is the one the Coordinator names (default: the mock/training environment). If any production
  blocker stays open, say "not production-ready" in the justification.

## Severity and tie-breaks (so two runs on the same evidence return the same verdict)

- **Hygiene** items are QL-04, RM-02 and DSN-02: stale numbers, line references and wording. A Hygiene Fail is listed under "Fix before merge" and does **not** by itself make the report No-Ship, **unless** the stale text misdescribes security or contract behaviour (then it is a Blocking Fail under the item that owns that behaviour, for example DSN-04). Every other item is **Blocking**.
- **Result files first.** QL-04, RM-02 and DSN-02 start from `docs/reviews/doc-consistency-result.json` (written by `pipeline/shared/doc_consistency.py`, like the secrets scan): every finding in it is a Hygiene Fail you cite verbatim, and you do not re-derive what the script already checked. You still read prose the script cannot parse (for example a sentence that misstates behaviour).
- **Tie-break 1, gaps only a human can close.** A missing or outdated approval, acceptance or ratification is **Needs Human Decision**, never Fail (CMP-06 example: the run state has no record of an approval a person must give). It is a Fail only if approval evidence was **self-recorded by an agent** or a required approval entry is absent for a stage the registry marks `approvalRequired` and that already completed on current evidence.
- **Tie-break 2, accepted risks.** An accepted-risk entry that names the item, carries "Accepted by the human on <date>", and whose scope includes the target environment turns a violation into **Pass (accepted risk)** with the entry cited. The same acceptance must appear in the risk register and the decisions log; if only one has it, report Needs Human Decision.
- **Tie-break 3, carried-forward verdicts** (re-review): a prior Pass is carried forward only if none of its evidence files is in the change list.

## 1. Story verification (the spec's criteria, re-checked in spirit)

| ID | Condition (check it on the code path, not on the test name) | Fail when |
|---|---|---|
| AC-01 | AC-1: available quantity is computed as on-hand minus active reservations and cannot go negative | stored separately and able to drift, or a path can make it negative |
| AC-02 | AC-2: reserving needs a known part, an existing **booked** job and a positive whole quantity; it creates an ACTIVE reservation linked to both and lowers availability by exactly that amount | a precondition is skipped or the amount differs |
| AC-03 | AC-3: a request over availability returns a conflict whose message tells the dispatcher what is available, and no reservation or stock change is made | the message is generic, or any state changes before the check |
| AC-04 | AC-4: a booked job's reservations are returned with part, quantity and status; behaviour for a job that is not booked is deliberate | fields are missing, or behaviour for a non-booked job is unspecified (then Needs Human Decision) |
| AC-05 | AC-5: release marks the reservation released and restores stock exactly once; the part stays on hand; a repeat release restores nothing | stock can be restored twice, or released stock is moved to another job |
| AC-06 | AC-6: unknown part, job or reservation ids give not-found; invalid quantity gives a validation error; failed requests change nothing | a failed request leaves partial state, or the wrong status class is returned |
| AC-07 | AC-7: data stays in the in-memory mock store, with no database or external service in `pom.xml`, imports, properties or the Angular code | any such dependency exists |
| AC-08 | Scope: every endpoint, class and field maps to an AC, an edge case, or an implementation-plan task, and nothing from the spec's "Out of scope" exists | behaviour beyond the story is present |

## 2. Quality audit

| ID | Condition | Fail when |
|---|---|---|
| QL-01 | Names and layering follow Feature 1 and `build-code-skill` (package-by-layer, constructor injection, `ResponseEntity<T>`, `ApiError` for 400 and 404) | a convention is broken without a recorded decision |
| QL-02 | The same validation or lookup is written once | it exists in two places that can drift (check quantity validation and the Angular job-loading code) |
| QL-03 | No dead configuration or code: every declared property, method and class is used | one is declared and never read (check the CORS property against where CORS is actually set) |
| QL-04 | Comments, descriptions and counts in docs match the code and the current test counts | a stale statement is found |
| QL-05 | Angular components render and delegate; HTTP calls live in `services/` only | business logic or an HTTP call is in a component |
| QL-06 | Per-request growth is bounded: lists, maps and locks do not grow forever from caller-chosen keys | an unbounded structure has no cap or accepted-risk note (Needs Human Decision if the mock environment makes it harmless) |

## 3. Security review (OWASP web and OWASP LLM lenses)

| ID | Condition | Fail when |
|---|---|---|
| SEC-01 | **Secrets-scan result for this diff is clean.** Read the result file the Coordinator names (default `docs/reviews/secrets-scan-result.json`): `verdict` is `clean`, `head` equals the commit named in your task prompt, `filesScanned` is above zero. Do not re-run the scan; list every entry in `allowMarkers` with whether its reason holds | the file is missing, stale, not `clean`, or an allow marker has no valid reason |
| SEC-02 | A03/A04: every state-changing endpoint (reserve, release) requires an authenticated caller, or an accepted-risk entry covers it in `risk-assessment-report.md` | no authentication and no accepted-risk entry; an entry that excludes this release target is Needs Human Decision |
| SEC-03 | A03: inputs are validated at the boundary for type, range and size (ids, quantity, free text) | a field accepts unbounded or wrongly typed input |
| SEC-04 | A05: error bodies do not echo unbounded caller input or internals (stack traces, class names) | raw input over a stated cap or an internal detail is returned |
| SEC-05 | A09/privacy: no customer name, technician name or phone number appears in logs, error bodies or MCP tool output beyond what a criterion requires | personal data is written to a log or returned without a criterion |
| SEC-06 | A05/A01: allowed origins are configured explicitly (never `*`), and state-changing requests cannot be triggered cross-origin by a plain form post | CORS is open, or hardcoded where the documented property is ignored |
| SEC-07 | LLM01 prompt injection: every path by which an agent can create a reservation passes the critic and a separate human confirmation; no text from notes or the backend can change a limit, quantity or tool choice | a write path skips the critic, or untrusted text reaches a decision |
| SEC-08 | LLM06 excessive agency: the agent tool surface is least-privilege (no release or stock-adjust tool, caps enforced in code, not in the prompt) | a tool can do more than the design allows |
| SEC-09 | LLM05 output handling: backend-supplied free text is sanitised before it reaches the model, and notes are never echoed | unsanitised text reaches model-visible output |
| SEC-10 | A04 business logic: the stock check and the write happen under one lock (backend) and one per-job lock (MCP server), so a race cannot over-reserve | check and write are separable |
| SEC-11 | A06/A08 supply chain: dependency and CI action versions are pinned, and end-of-life versions are noted | a floating tag or unpinned dependency exists (Needs Human Decision for a version-age note) |

## 4. Compliance (committed rules from earlier sessions)

Open each file in `pipeline/rules/` whose `Applies to:` line matches the code under review (Grep that line first).

| ID | Condition | Fail when |
|---|---|---|
| CMP-01 | `technician-booking-conflicts.md`: Feature 2 never recomputes or changes the 45-minute travel buffer, job availability or booking conflicts. The read-only availability adapter of B3 s.9, which only relays Feature 1's own result (including `bufferMinutes`), is outside this rule (human decision 2026-12-10, `feature-2-decisions.md`) | any Feature 2 source recomputes or modifies them, or the adapter does more than relay |
| CMP-02 | `job-notes-injection-guardrail.md`: notes are forwarded verbatim (max 500 chars), a critic block or error makes no write, and human confirmation is separate | a bullet of the rule is not met in `critic.py`, `server.py` or their tests |
| CMP-03 | `memory-retention-rule.md`: applies only if memory code changed; otherwise record "not applicable" with the reason | memory code changed and the rule is not met |
| CMP-04 | `AGENTS.md`: no database or external service, seeded mock data, constructor injection, the 400 and 404 `ApiError` shape | a convention is broken |
| CMP-05 | Every entry in `pipeline/decisions/feature-2-decisions.md` is reflected in the code or marked superseded | a decision has no trace in the code |
| CMP-06 | Human gates were honoured: `pipeline-state.json` records approvals for the stages that require them, by a human | a gate is missing or self-recorded |

## 5. Design alignment (earlier architecture and requirements; drift and scope creep)

| ID | Condition | Fail when |
|---|---|---|
| DSN-01 | Each decision in `architecture-adr.md` is implemented as written, including the order of checks and the HTTP status of each failure | code differs from the ADR and no review or decision records the change (Needs Human Decision if the difference is arguably better) |
| DSN-02 | Every `implementation-plan.md` task is delivered, and the developer's traceability table has no untraced public class or method | a task is missing, or a public element has no ADR or plan line |
| DSN-03 | Promises in `tool-design.md` and `security-design.md` exist in code (logging, limits, output shape, fail-closed behaviour) | a documented behaviour is absent |
| DSN-04 | Public contracts match their documents: REST shapes against `tools/parts-stock-tool.md` and the Python client's models | a field or status differs |
| DSN-05 | The stage wiring works: every stage owner in `pipeline/stages.json` is in the Coordinator's `Agent(...)` list and has an agent file | an owner cannot be dispatched |
| RM-01 | Every risk ID in `risk-assessment-report.md` names a mitigation that exists in code or tests (spot-check at least one per category) | a claimed mitigation is not in the code |
| RM-02 | Measured claims in the report (test counts, gate results) equal the current numbers in `validation-results.md`, and a pending gate is shown as pending | a number is stale or a pending gate is shown as passed |
| RM-03 | Production blockers listed in the report's go/no-go section are not claimed closed, and the report's verdict scope matches this review's target | a blocker is claimed closed without evidence |

## Rules for the reviewer

- Never mark Pass without having read the code path. "The test passes" is not evidence for this checklist.
- An item you cannot check (missing file, unreadable) is a Fail with the missing path, not a Pass.
- If everything passes, say whether the checklist could have failed: name the item most likely to have caught a defect and why it did not.

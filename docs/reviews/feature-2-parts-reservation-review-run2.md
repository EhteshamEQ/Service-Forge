> **Run 2, independent review after the run 1 fixes** (told not to read earlier reports). Saved verbatim by `pipeline/shared/save_review_report.py` from agent ae5d2638c9c6eb316 (report SHA-256 c556471e061d191f); nothing below the line was edited.

---

# Review: feature-2-parts-reservation

Commit: 678f070. The working tree has uncommitted changes, and the secrets scan covered the working tree. Target environment: mock/training. Date: 2026-12-09.

The checklist (`.claude/rules/review-checklist-rule.md`) was read in full before any code. I did not open anything under `docs/reviews/` except `secrets-scan-result.json`. Test counts were verified by counting test annotations and `def test_` in source. I could not run the suites. Line numbers are from files as read.

**This code is not production-ready.** The report's own blockers are still open (risk-assessment-report.md:87-93), and a further bypass is recorded as SEC-07.

## 1. Story verification

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| AC-01 | Pass | PartsReservationService.java:101-103; MockDataStore.java:161-167; Part.java:11-16 | Available is derived on every read as on-hand minus ACTIVE quantities. Nothing is stored. `Part.onHandQuantity` is final. Reserve rejects `quantity > available` (Service:58), so no path makes it negative. |
| AC-02 | Pass | CreateReservationRequest.java:38-46; Service:45-64; MockDataStore.java:170-176 | Quantity is an integer token of at least 1. The job must exist, otherwise 404. The part must exist, otherwise 404. Booked means SCHEDULED (Service:53). An ACTIVE reservation is appended with job and part ids. Availability drops by exactly the quantity because it is derived. |
| AC-03 | Pass | Service:57-61 | The 409 message reads "Only N of '<part>' available; requested Q". Every failing check throws before `addReservation` (Service:62). The id sequence is not consumed on failure. |
| AC-04 | Pass | Service:68-77; ReservationView.java:8-9; pipeline-state.json:54 | The list returns id, jobId, partId, partName, quantity, status and createdAt. A non-booked job is deliberately allowed: the human approved ADR open question 4 (state file `approvalEvidence`, item 4). |
| AC-05 | Pass | Service:83-92 | Release only flips ACTIVE to RELEASED, under the lock. A repeat release returns 200 with no change. `setStatus` is called only here, so there is no second path. Nothing is transferred to another job. |
| AC-06 | Pass | Controller:47-54, 66-89; CreateReservationRequest.java:52-60; Service:47-56 | Quantity errors are 400. Unknown or non-id part, job and reservation ids are 404. Missing `partId` is 400. Invalid quantity beats unknown ids, which beat not-booked (409), which beats insufficient stock (409). 405 and 415 stay Spring defaults, as ADR item 5 states. |
| AC-07 | Pass | backend/pom.xml:24-38; application.properties:1-8; MockDataStore.java:30-64; frontend environment.ts | The pom has only web, validation and test starters. No datasource property exists. The Angular app calls only the backend. The MCP client uses stdlib urllib to loopback (client.py:43). |
| AC-08 | Needs Human Decision | MockDataStore.java:106-122; TechnicianController.java:54-78; TechnicianAvailabilityService.java:75-87; server.py (all); critic.py (all) | Everything backend-side maps to the spec or the plan. The MCP server, the critic, the technician-availability endpoint and its helper extraction, DUP-01, CAP-01, the lockout and the dispatch brief map only to the B3/B4 designs, not to a spec AC or plan task T-01..T-06. No "Out of scope" item exists: no stock adjustment, auto-release or purchasing. |

## 2. Quality audit

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| QL-01 | Pass | Controller:28-34, 37-64; build-code-skill SKILL.md | Package-by-layer, constructor injection, `ResponseEntity<T>`, and `ApiError` for 400, 404 and 409 are all followed. Advisory: `dto/CreateReservationRequest` imports `service` exceptions (CreateReservationRequest.java:4-5), which is an upward dependency. |
| QL-02 | Pass | RequestText.java:13; CreateReservationRequest.java:43; Service:47-49; QuantityRuleSingleSourceTest.java:29-39; technician.service.ts:15-21; parts-reservation.service.ts:22-29 | The rule's message is defined once. The literal `<1` threshold appears in the DTO and the service. The ADR requires both layers, and the tests (valid 1 through HTTP, 0 at both layers) catch a stricter drift. Angular job loading reuses `TechnicianService`, and the component adds no second copy (component.ts:25-31). |
| QL-03 | Pass | ServiceForgeApplication.java:19-26; application.properties:8; CorsConfigTest.java:27, 46-50 | `serviceforge.cors.allowed-origin` is now read by the bean and a test proves the setting takes effect. No unused declarations were found in the Java, Python or Angular sources. Note: the test-only `feature2.verification.isolated` (PartsReservationApiTest.java:43) is never read. It exists to give a distinct Spring test-context cache key (verification-report.md:24), so I did not fail it. |
| QL-04 | **Fail** | validation-results.md:8-12 and 22-44; feature-2-parts-reservation.md:5; backend/pom.xml:18; feature-2-decisions.md:64 | validation-results.md still shows "After C1 = 103 / 95 / 28" as the table and as the "verbatim output" (Tests run: 103, Ran 95, Ran 28). The line-17 paragraph says 115 / 98 / 36, and my count of the source confirms 115 / 98 / 36. There is no verbatim output for the current runs. Also stale: the spec status "Candidate-built / in progress", the pom description naming only "Feature 1", and the decisions-log totals at line 64. |
| QL-05 | Pass | parts-reservation.component.ts:25-91; parts-reservation.service.ts:17-41 | The component only delegates and shows errors (line 63 comment: the backend owns validation). All HTTP is in the services. |
| QL-06 | Pass | MockDataStore.java:36, 161-167; server.py:298-324; test_guardrail.py:163-197; risk-assessment-report.md:38 (T-8) | The backend `reservations` list is unbounded, because a reserve and release loop grows it and `activeQuantityFor` scans all of it. T-8 covers exactly this, scoped to the mock environment, and states "Accepted by the human on 2026-12-09". The MCP lock table is reference-counted and tested. Caveat: that acceptance is prose only. It is not in the state file or the decisions log, so I could not confirm who recorded it. T-8 itself says to revisit this before production. |

## 3. Security review

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | docs/reviews/secrets-scan-result.json:2-4, 15-18; secrets_scan.py:101-108 | `verdict` is clean. `head` is 678f070, which matches the named commit. `filesScanned` is 166. `allowMarkers` is empty, so there is nothing to justify. Tracked mode also scans untracked, non-ignored files (secrets_scan.py:107), so the dirty tree is covered. I cannot confirm nothing changed after the scan, since I cannot re-hash. |
| SEC-02 | Needs Human Decision | Controller:47-64; application.properties:3-4; risk-assessment-report.md:55 (C-3), 85-95 | Reserve and release have no authentication. C-3 records this with mitigations of loopback binding and stdio. It is rated "High for production" and is listed as production blocker 2. Unlike T-8 and C-5, it does not say a human accepted it for the mock environment. |
| SEC-03 | Pass | CreateReservationRequest.java:38-60; Controller:47-54, 71-74 | Quantity must be an integer token that fits `int` and is at least 1. `partId` must be an integer token within `long`. Path ids are `Long`. There is no free-text field. Rejected strings are echoed only up to 80 characters. There is no explicit request-body size cap. The limit is Jackson's defaults, and the backend is loopback-only. |
| SEC-04 | Pass | RequestText.java:10, 22-32; Controller:71-84; ErrorEchoCapTest.java:37-59 | Echoed caller text is capped at 80 characters, with a surrogate-pair guard. Other error bodies are fixed text or built from `Long` ids or seeded part names. There are no stack traces or class names. |
| SEC-05 | Needs Human Decision | server.py:248-250 (technician `name` in the dispatch brief); tool-design.md:130, 135; server.py (no `customerName`) | Customer names are never emitted, and there is no logging in the backend or the MCP server. The brief resource does return technician names (sanitised to 80 characters). That comes from the B3 tool design, not from a spec acceptance criterion. |
| SEC-06 | Pass | ServiceForgeApplication.java:17-29; CorsConfigTest.java:39-77 | A single explicit origin comes from the property, with a localhost:4200 default and no wildcard. Only GET, POST and OPTIONS are allowed. An unlisted Origin on release gets 403 and changes nothing (CorsConfigTest.java:60-77). A plain form post cannot create a reservation, because the body must be JSON and a form content type gets 415. |
| SEC-07 | **Fail** | PartsReservationController.java:47-64; settings.json:1-15; pipeline-coordinator.md:4; qa-agent.md:4; developer-agent.md:4; bugfix.md:4; application.properties:3-4; server.py:417-465 | The critic, caps, per-job lock and budget exist only inside the MCP server. The backend REST write path is unauthenticated, and four agents hold Bash. Those are the Coordinator, qa-agent, developer-agent and bugfix. Nothing in code or `.claude/settings.json` stops them from POSTing a reservation or release to `localhost:8080`. The only hook is the secrets guard. The loopback binding limits who can connect, not what an agent with Bash does. The risk report's blockers and C-3 do not name this path. The MCP route itself is sound. Every call runs the in-memory checks and critic steps in order, notes cannot change a limit, quantity or tool, and human confirmation is host-side only (the T-2 omission bypass and B-2 are documented). |
| SEC-08 | Pass | server.py:349-518 (3 tools), 496-502; server.py:74-110 | The MCP surface has two read tools and one write tool, with no release or stock-adjust tool. Caps of 5 per call, 10 per process and 5 per job are enforced in code before any HTTP call. The Bash side-channel is recorded under SEC-07, not here. |
| SEC-09 | Pass | sanitize.py:13-21; server.py:186, 199, 412, 458, 536, 249; critic.py:209-215 (block_message) | Every backend string is sanitised (names to 80 characters, messages to 300). `status` and `createdAt` are validated against known values and an ISO pattern. Block text uses rule ids and fixed sentences. Notes are never echoed, stored or sent to the backend. The POST body is only `partId` and `quantity` (server.py:447). A hostile but printable part name still reaches the model, which the security design states as a residual. |
| SEC-10 | Pass | MockDataStore.java:125-132, 178-182; Service:46-64, 84-91; server.py:420-447 | The backend check and write are in one `withPartsLock` critical section. Raw accessors refuse to run unless the lock is held. The MCP side holds the per-job lock from the critic read through the POST. The call is shielded from cancellation (server.py:516-518), and a test covers it (test_guardrail.py:144). |
| SEC-11 | Pass | c1-verify.yml:14, 15, 27, 28, 32; pyproject.toml:6, 12; backend/pom.xml:10; frontend/package.json:10-26; risk-assessment-report.md:57 (C-5) | The Spring parent (3.2.5), `mcp==2.3.0` and `tiktoken==0.9.0` are pinned. The npm lock is committed. These are floating or old: `@v4`/`@v5` action tags, `ubuntu-latest`, `setuptools>=68`, caret ranges in the Angular dependencies, and Spring Boot 3.2.5 and Angular 17 being past end-of-life. C-5 records all of them and says "Accepted by the human on 2026-12-09 for the mock/training environment". The same caveat as QL-06 applies: the acceptance is prose only. It is not valid for production. |

## 4. Compliance

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| CMP-01 | Needs Human Decision | Feature2IsolationTest.java:43-54, 118+; server.py:350-359, 373-391; models.py:26-32; tool-design.md:23-24 | No Java Feature 2 source reads or changes the buffer, and the isolation test pins that. The MCP tool `get_technician_availability` does read availability and the buffer through a backend adapter. It never recomputes them, and the B3 decision approves it. The checklist wording ("never reads") is stricter than the approved design. Also, B3 changed Feature 1's `TechnicianAvailabilityService` (the helper at lines 75-100). That change is recorded in tool-design §9 and the B3 decision. |
| CMP-02 | Pass | critic.py:140-161, 163-184; server.py:496-518; test_critic.py:8-45 (36 attacks), 47-74 (26 benign); test_guardrail.py:107, 117-160, 200-335 | Notes pass verbatim up to 500 characters. A block or error means no POST. Fail-closed, lockout, no-echo and sanitiser tests exist. Both corpus sizes match the report. Human confirmation is host-side only, as the rule itself states. Minor: `normalize()` runs before the length check (critic.py:145-146), although the design says oversize notes are never scanned further. |
| CMP-03 | Pass | git status (no `memory_pipeline/` change) | Not applicable: no memory code changed. |
| CMP-04 | Pass | pom.xml; MockDataStore.java:40-64; Service:26-28; Controller:33-35; ApiError.java | There is no database or external service. Data is seeded. Injection is by constructor. The 400 and 404 bodies use `ApiError`. Tests use field `@Autowired`, which is test-only. |
| CMP-05 | **Fail** | feature-2-decisions.md:64 (totals "103, 95, 28"); feature-2-decisions.md:66 ("no local settings change"); .claude/settings.json:1-15; feature-2-decisions.md:59-60 | Two entries no longer match reality and are not marked superseded. The C1 totals are now 115 / 98 / 36. The "no local settings change" decision conflicts with the new `.claude/settings.json`. No C2 entry records the CORS property, the loopback bind, the echo cap or the review stage. Every other entry has a code trace: derived availability, one lock, the defaults, B3 limits, B4 critic, the lockout and the read-only profile. |
| CMP-06 | Needs Human Decision | pipeline-state.json:20-23, 52-56, 114-122, 125 (verification approval evidence "54 backend tests"); stages.json:22-31, 51-59 | Human approvals are recorded (`responder: human`) for requirements, architecture-review and verification. But the state file has no `planning` stage and no `review` stage, and the verification owner is still `tester-agent`. The verification approval covers the old 54-test run, not the current qa-agent run (115 tests) or the C2 production-code fixes. The decisions log says the state was "left as is". Whether to reopen verification and re-approve is for a human. |

## 5. Design alignment

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| DSN-01 | Needs Human Decision | architecture-adr.md:41-42 and 202-203; Service:50-53; feature-2-decisions.md:59-60; Feature2IsolationTest (both-unknown not pinned) | The ADR says to look up the part, then the job status. The code looks up the job, then the part, and they differ only in which 404 message wins when both ids are unknown. The decisions log records this as an open item for a human. Everything else matches: the HTTP status of each failure, the single lock, views, the `findJobStatus` copy and `ofNullable`, 404 for non-id path or body ids, and controller-local handlers. B3 touched `TechnicianAvailabilityService`, which ADR item 7 forbade. That change is recorded in the B3 decision. |
| DSN-02 | **Fail** | pipeline/feature-2-parts-reservation/ (no developer traceability table); implementation-plan.md:3-8; RequestText.java:7-32; ServiceForgeApplication.java:17-29 | T-01..T-06 are delivered. No developer traceability table exists in the workspace to check, and a missing check item is a Fail. Public elements with no ADR or plan line include `RequestText`, `capForEcho` and `MAX_ECHO_LENGTH`, plus the CORS property and loopback bind. All of these came from the review fixes. |
| DSN-03 | Pass | server.py:496-518 (order), 442-452 (budget refund), 101-110 (read-only parse); critic.py; client.py:43 | The promised order of checks, limits, fail-closed behaviour, lockout, INJ-07 on the raw string, DUP/CAP and the output shape are all in code. The tool design's logging line ("tool name and outcome only") is a ceiling. The code logs nothing, which is consistent with it, and C-2 states the audit trail is unbuilt. |
| DSN-04 | Pass | ReservationView.java:8-9; PartView.java:4; Service:54-60; parts-stock-tool.md:36-39, 64-69, 83-85; models.py:8-23; ContractShapeTest | JSON fields, the 400/404/409 messages and statuses, and the Python models match the contract document. |
| DSN-05 | Pass | stages.json (owners: ba, architect, design-review, developer, qa, review); pipeline-coordinator.md:4; .claude/agents/*.md; .github/agents/*.agent.md | Every owner and participant is in the Coordinator's `Agent(...)` list and has an agent file and a Copilot counterpart. I could not run `test_registry_consistency`, and validation-results.md does not report it. |
| RM-01 | Pass | server.py:496-502; client.py:43; application.properties:4; CorsConfigTest.java:79-82; test_guardrail.py:78, 163-197, 274-295; c1-verify.yml:32 | Spot-checked mitigations exist, one or more per category: T-8 and T-4, B-1 and B-3, C-1, C-3 and C-5. The 36 / 26 corpus counts match test_critic.py. |
| RM-02 | Pass | risk-assessment-report.md:78 and 99; validation-results.md:17; the test sources | The report's 115 / 98 / 36 match my counts: backend 103 + 12, MCP 91 + 4 + 3, pipeline plus memory 25 + 11. G10 is shown as PENDING, not passed. The stale material in validation-results.md is QL-04, not a report mismatch. |
| RM-03 | Pass | risk-assessment-report.md:10, 83-95 | The conditional GO for mock, NO-GO for production, with blockers 1-5 listed as open, matches this review's target. The report omits the Bash-to-REST bypass (SEC-07) from its blockers. |

## Needs human decision

1. **AC-08, scope.** Do the MCP server, the critic, the technician-availability endpoint and the dispatch brief count as Feature 2? The options are:
   - amend the spec and plan to include them;
   - record the B3/B4 designs as the authority;
   - split them into a separate feature.
2. **SEC-02, authentication.** The options are:
   - record in the decisions log that no authentication is accepted for the mock environment only (C-3 plus the loopback bind);
   - add authentication or a shared token.
3. **SEC-05, technician names.** The options are:
   - keep names in the brief because the design wants dispatcher-readable output;
   - emit ids only.
4. **CMP-01, buffer wording.** The options are:
   - amend the checklist to say "recomputes or changes";
   - accept that the read-only relay is outside the rule;
   - remove the MCP availability tool.
5. **CMP-06, stale gates.** The options are:
   - accept the legacy state file as already documented ("left as is");
   - reopen verification through the state CLI and record a human approval on the qa-agent evidence.
6. **DSN-01, check order.** The options are:
   - amend the ADR to "job, then part";
   - change the code to "part, then job" (message precedence only).

## Failures

- **QL-04.** validation-results.md sections 1 and 2 still present 103 / 95 / 28 as current evidence, and no verbatim output exists for 115 / 98 / 36.
  - Smallest change: re-run the three suites and replace the table and the verbatim blocks.
  - Also fix the spec status line (feature-2-parts-reservation.md:5), the pom description (pom.xml:18) and the decisions totals (feature-2-decisions.md:64).
- **SEC-07.** Agents with Bash can POST reservation and release directly to the unauthenticated backend, skipping the critic, caps and per-job lock.
  - Smallest change: add a harness-level deny in `.claude/settings.json` for backend POSTs from Bash. Alternatively, move DUP/CAP enforcement into the backend. As a minimum, add the path to the risk report with an explicit human acceptance for the mock environment.
- **CMP-05.** Two decision entries are stale and not marked superseded.
  - Smallest change: append a C2 entry that supersedes the totals and the "no settings change" entry, and records the CORS, loopback, echo-cap and review-stage decisions.
- **DSN-02.** There is no developer traceability table.
  - Smallest change: add one for the public classes and methods. It must include `RequestText`, `capForEcho`, the CORS property, the loopback bind and the availability endpoint, each mapped to an ADR line, plan task or review-fix id.

## Totals

- Pass: 29
- Fail: 4 (QL-04, SEC-07, CMP-05, DSN-02)
- Needs Human Decision: 6 (AC-08, SEC-02, SEC-05, CMP-01, CMP-06, DSN-01)

The total is 39 items.

## Recommendation

**No-Ship.** Any Fail means No-Ship: QL-04, SEC-07, CMP-05 and DSN-02.

The backend itself (AC-01 to AC-07, SEC-03/04/06/10) held up under adversarial reading. The blocking problem is SEC-07: the critic-guarded route is not the only agent route to a reservation. The other three Fails are documentation and traceability gaps that are cheap to fix.

Two further points before any mock-environment Ship:
- Gate G10, the live smoke test against the real backend, is still pending (risk-assessment-report.md:79). The report's own GO is conditional on it.
- The six Needs Human Decision items need an owner's answer.

Not production-ready, for these reasons:
- There is no authentication.
- There is no audit log.
- Job notes are agent-supplied, so omission bypasses the screen.
- The host does not enforce showing the raw tool arguments.
- The per-process budget and lock do not hold across processes.
- The backend reservation list is unbounded.
- Dependencies are unpinned or past end-of-life.

Recommendation only: a human owns the ship decision.

STATUS: DONE

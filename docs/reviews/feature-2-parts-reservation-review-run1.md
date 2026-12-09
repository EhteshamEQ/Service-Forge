> **Run 1, first review of the unchanged C1 code** (independent, no earlier report). Saved verbatim by `pipeline/shared/save_review_report.py` from agent a260785f3a1ed7d8f (report SHA-256 3bffe071aa1379ff); the report below the line is unedited, and the Coordinator section at the end was added afterwards.

---

# Review: feature-2-parts-reservation

Commit: 678f070 (working tree also holds uncommitted C2 files). Target environment: mock/training. Date: 2026-12-09. This is not production-ready (see Recommendation).

I read `.claude/rules/review-checklist-rule.md` first. Then I read the spec, ADR, plan, decisions, rules, both risk and validation reports, the backend Feature 2 code, the Angular code, the MCP server (`server.py`, `critic.py`, `client.py`, `sanitize.py`, `models.py`), `pom.xml`, the properties file, `ServiceForgeApplication.java`, the CI workflow and `pipeline-state.json`. I ran no commands. `validation-results.md` was treated as a claim, not as evidence.

## 1. Story verification

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| AC-01 | Pass | `backend/.../service/PartsReservationService.java:100-102`, `model/Part.java:9-17`, `data/MockDataStore.java:161-167,170-176` | Available is derived on every read as on-hand minus the sum of ACTIVE reservations. `Part` is immutable, so no stored counter exists. The only reservation-creating path is `reserve` (`:56-61`), which rejects any quantity above available, so the value cannot go negative. I looked for a second path to `addReservation` and found none. |
| AC-02 | Pass | `PartsReservationService.java:44-63` | Preconditions are checked in this order. Quantity must be at least 1. The job must exist. The part must exist. The job must be `SCHEDULED`. The quantity must not exceed availability. The reservation is created ACTIVE with job id and part id. The view comes from the same lock, so availability drops by exactly the quantity. |
| AC-03 | Pass | `PartsReservationService.java:56-60` | The conflict message reads "Only N of '<part>' available; requested M" and tells the dispatcher what is available. It is thrown before `addReservation`, so there is no state change. |
| AC-04 | Pass | `PartsReservationService.java:67-76`, `dto/ReservationView.java:8-9` | The view carries part id, part name, quantity and status. Listing is allowed for any existing job, whatever its status. That is deliberate: it is an accepted default in `feature-2-decisions.md` and in the human approval recorded in `pipeline-state.json`. |
| AC-05 | Pass | `PartsReservationService.java:82-91`, `PartsReservationController.java:60-63` | Release only flips ACTIVE to RELEASED, inside the lock. A repeat release changes nothing and returns 200. Nothing is stored that could be restored twice. On-hand never changes and nothing moves to another job. |
| AC-06 | Pass | `PartsReservationController.java:65-88`, `dto/CreateReservationRequest.java:38-60`, `PartsReservationService.java:46-56` | Unknown part, job and reservation ids give 404. A non-numeric path id gives 404 (`:70-73`). Invalid quantity gives 400, under a strict integer-token rule. A present but unmatched body `partId` gives 404. Every throw happens before the write. |
| AC-07 | Pass | `backend/pom.xml:24-38`, `application.properties:1-5`, `MockDataStore.java:30-38`, `frontend/.../parts-reservation.service.ts:17-42` | The dependencies are web, validation and test only. There is no datasource property. State lives in `ArrayList`s seeded by `@PostConstruct`. The Angular code calls only the ServiceForge backend. |
| AC-08 | Needs Human Decision | `TechnicianController.java:54-77`, `TechnicianAvailabilityService.java:75-87`, `tools/serviceforge_dispatch_mcp/`, `server.py:239-294` | The spec's story and artifact list, and the plan T-01 to T-06, contain no availability endpoint, MCP server, critic, brief or `jobNotes`. These were added by B3 and B4 and are recorded in `feature-2-decisions.md`. Nothing from the spec's "Out of scope" list exists (no stock adjust, no auto-release). |

## 2. Quality audit

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| QL-01 | Pass | `PartsReservationController.java:27-34`, `PartsReservationService.java:25`, `JobController.java:14-22`, `build-code-skill/SKILL.md:10-27` | Package-by-layer is followed. Injection is by constructor. Every endpoint returns `ResponseEntity<T>`. 400 and 404 use `ApiError`, and creation returns 201. The `JsonNode` quantity rule and the controller-local handlers are ADR decisions (ADR items 4-5). |
| QL-02 | Fail | `frontend/.../parts-reservation.service.ts:22-29` against `technician.service.ts:15-21`; `PartsReservationService.java:46-48` against `CreateReservationRequest.java:38-46` | The Angular job loading is written twice. `getAllJobs()` re-implements the `/technicians` and `/technicians/{id}/jobs` calls that `TechnicianService` already owns, with the URLs duplicated in two services. The quantity-at-least-1 rule is also written twice, in the DTO and in the service, with different messages. Both copies can drift. |
| QL-03 | Fail | `application.properties:4-5` against `ServiceForgeApplication.java:21-24` | `serviceforge.cors.allowed-origin` is declared and never read. A repo-wide Grep found no `@Value` or property use. CORS is hardcoded to `http://localhost:4200`. `allowedMethods("PUT","DELETE")` is also never used by any endpoint. |
| QL-04 | Fail | `verification-report.md:9`, `risk-assessment-report.md:76,97`, `application.properties:4`, `tools/parts-stock-tool.md:10-11` against `server.py:195` | Several statements are stale. The verification report says 54 backend tests, but the current count is 103 (`validation-results.md:10`). The risk report says MCP 91 and backend 71, but the current counts are 95 and 103. The properties comment says "CORS for the local Angular dev server" about an ignored property. The tool contract says hints are "never by parsing backend text", but `describe_write_failure` chooses its hint from `error.message.startswith("No part with id")`. That matches `tool-design.md:63-66`, so the two documents contradict each other. |
| QL-05 | Pass | `parts-reservation.component.ts:25-91`, `parts-reservation.component.html` | The component only renders and delegates. The comment at `:63` says the backend owns validation. No `HttpClient` is used in a component. All HTTP lives in `services/` and uses `environment.apiBaseUrl`. |
| QL-06 | Fail | `server.py:307,389`; `MockDataStore.java:36,170-176,163-166` | `job_locks` is a dict keyed by a caller-chosen `jobId` (any value up to 2^63-1). It is never evicted. The entry is created before the job-exists check, so a 404 job still adds a lock. 404s spend no budget and do not count toward the lockout. On the backend, `reservations` only ever grows. A reserve/release loop on one unit grows it without limit, `activeQuantityFor` scans the whole list, and the endpoints are unauthenticated. Grep found no cap and no accepted-risk note for either structure. |

## 3. Security review

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| SEC-01 | Pass | `docs/reviews/secrets-scan-result.json:2-18`, `pipeline/shared/secrets_scan.py:107,133` | `verdict` is `clean`, `head` is `678f070` (matches the commit named), `filesScanned` is 161, `findings` is empty and `allowMarkers` is empty, so there is no marker to justify. `--tracked` mode includes untracked non-ignored files (`secrets_scan.py:107`), so the uncommitted C2 files were in scope. I did not re-run the scan and cannot recompute `contentSha256`. |
| SEC-02 | Pass | `PartsReservationController.java:46-63`, `risk-assessment-report.md:54` (C-3), `:83` | Reserve and release have no authentication. Entry C-3 records this ("no authentication ... on the MCP server or backend"). The entry rates it High for production and gives a conditional GO for mock only. Its scope includes this mock target, so it is not Needs Human Decision. It remains a production blocker. |
| SEC-03 | Pass | `CreateReservationRequest.java:38-60`, `server.py:217-222,465`, `critic.py:15,146` | Quantity must be an integer token that fits in `int` and is at least 1. `partId` must be an integral long. Path ids are `Long`. MCP ids are checked from 1 to 2^63-1, quantity is capped at 5, and `jobNotes` is capped at 500 in code. The body has no explicit size cap, but a wrongly typed field is rejected. The echo problem is SEC-04. |
| SEC-04 | Fail | `PartsReservationController.java:72` (`e.getValue()`), `CreateReservationRequest.java:57` (`partId.asText()`) | The 404 bodies echo raw caller input with no length cap. The path-variable text is echoed on a mismatch. A body `partId` string of any size is echoed. Only the Python client truncates (300 characters, `client.py:103`). No stack traces or class names are returned. |
| SEC-05 | Needs Human Decision | `server.py:247-249`, `tool-design.md:126-131` | The dispatch-brief resource emits technician names. Nothing in the spec's criteria requires them, and ids would serve the prompt. No customer name appears in logs, error bodies, reservation views or MCP output. There is no logging at all. Options: (a) accept the names as design-approved and sanitised, or (b) emit ids only. |
| SEC-06 | Fail | `ServiceForgeApplication.java:21-24`, `application.properties:5` | The origin is explicit and is not `*`. But it is hardcoded and the documented property is ignored, which is the Fail condition. No test covers CORS. `release` takes no body and no token, so Spring's global CORS mapping is the only barrier to a cross-origin form post. |
| SEC-07 | Needs Human Decision | `server.py:386-434,485-487`, `.mcp.json:1-12`, `.claude/settings.json:1-15`, `risk-assessment-report.md:32,54` | The only MCP write path goes through the critic, with a fail-closed per-job lock and no retry. No note or backend text can change a limit, quantity or tool choice (the critic reads typed ints and statuses only). Open points: (1) human confirmation is host-side. No code, setting or `.mcp.json` entry in the repo enforces or shows it. (2) Omitting `jobNotes` skips the notes screen (T-2, a documented production blocker). (3) The unauthenticated backend REST path accepts reservations with no critic, so any agent holding Bash or HTTP access bypasses the guardrails. Options: accept for mock and record it, restrict agent tool lists or add a hook denying POSTs to :8080, or move the critic checks into the backend. |
| SEC-08 | Pass | `server.py:318-434`, `client.py:57-58` | There are exactly three tools: two reads and one write. No release or stock-adjust tool exists. The caps (5 per call, 10 per process, 5 per job), the lockout and read-only mode are enforced in code (`:455-471`, `critic.py:180`), not in the prompt. |
| SEC-09 | Pass | `sanitize.py:13-21`, `server.py:168-169,185,198,381,427,505,248`, `models.py:8-32` | `sanitize_text` is applied to part names, technician names, catalog names and backend error messages. `status` and `createdAt` are validated against fixed shapes (`:423`). The other output fields are typed numbers or booleans. Block messages use rule ids and fixed sentences only (`:208-214`). Notes are never echoed. |
| SEC-10 | Pass | `MockDataStore.java:125-132`, `PartsReservationService.java:44-63`, `server.py:389-421` | The backend check and write run in one `ReentrantLock` section. The MCP read, budget take and POST run in one per-job `asyncio.Lock`, shielded from cancellation (`:485-487`). Entity accessors refuse to run without the lock (`MockDataStore.java:178-182`). |
| SEC-11 | Fail | `.github/workflows/c1-verify.yml:12,14,15,25,27,28` | Actions are pinned only to major tags (`checkout@v4`, `setup-java@v4`, `setup-python@v5`). Runners are `ubuntu-latest`. `pyproject.toml:9` has `setuptools>=68`. Pinned: `mcp==2.3.0` and `tiktoken==0.9.0`, the Spring Boot parent 3.2.5, and `frontend/package-lock.json`. The version-age note is for a human to confirm: Spring Boot 3.2.x and Angular 17 are past their open-source support windows. This is from my recollection of the vendor dates and is not stated in the repo. |

## 4. Compliance

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| CMP-01 | Needs Human Decision | `PartsReservationService.java`, `MockDataStore.java`, `PartsReservationController.java` (no buffer or availability references found), `server.py:322,356`, `models.py:29` | The backend parts code never references the buffer. The MCP package does read it. `get_technician_availability` reads job availability and the 45-minute buffer through the backend, and exposes `bufferMinutes`. It never changes them. The test plan treats "Feature 2 source" as the backend only. Options: confirm the MCP is out of CMP-01's meaning, or move the availability tool out of Feature 2. |
| CMP-02 | Pass | `critic.py:15,140-161,163-187`, `server.py:455-487,208-214,386-421`, `tests/test_guardrail.py:62-296`, `test_critic.py:88-212` | Notes are capped at 500 in code and never altered or forwarded to the backend. A critic block, error or timeout makes no write, including the 8 s deadline and the fail-closed except clause. Three blocks cause a lockout. Human confirmation is stated as separate and critic approval never substitutes for it (`INSTRUCTIONS`, `prep_job_dispatch`). The rule's required test families are present. |
| CMP-03 | Pass | `git status` shown in the task context | Not applicable. No file under `memory_pipeline/` changed, and Feature 2 code does not read or write long-term memory. |
| CMP-04 | Pass | `pom.xml:24-38`, `MockDataStore.java:30-64`, `PartsReservationController.java:32`, `:65-88` | No database or external service. Data is seeded mock data. Injection is by constructor. 400 and 404 use the `ApiError` shape. |
| CMP-05 | Pass | `feature-2-decisions.md:7-74` against `MockDataStore.java:106-132`, `PartsReservationService.java:44-91`, `server.py:455-471`, `critic.py:163-187`, `stages.json:42-50` | Each decision has a trace. Derived availability, the single lock, 409 for a non-booked job, 200 on repeat release, list and release for any job, the copy-based `findJobStatus`, the three tools and their caps, the critic with DUP and CAP and lockout and read-only, `qa-agent` owning verification, and the new `planning` stage are all in code or config. The one open item (ADR check order) is not a decision. It is carried under DSN-01. |
| CMP-06 | Needs Human Decision | `pipeline-state.json:20-23,52-56,119-123,294-321`, `stages.json:51-59` | Human approvals are recorded for requirements, architecture-review and verification, with `responder: human`. I cannot confirm from the file alone that they were not self-recorded, because the evidence strings are generic. The verification approval (2026-12-08T22:28Z) covered the 54-test run, with owner `tester-agent`. It does not cover the C1 evidence (103 tests, `qa-agent`). The B3 and B4 design approvals are claimed in `tool-design.md:3` and `security-design.md:3` but have no state record. The new `review` stage (approval required) has no state entry yet. Decision: ask the human to re-confirm the verification gate against the C1 evidence and record the review gate. |

## 5. Design alignment

| ID | Verdict | Evidence | Finding or reason |
|---|---|---|---|
| DSN-01 | Needs Human Decision | `architecture-adr.md:41-42` against `PartsReservationService.java:49-51`, `feature-2-decisions.md:60-61` | The ADR lists "find the part, find the job status". The code looks up the job first, then the part. The result differs only when both ids are unknown (which 404 message appears). The decision log flags this as an open item and says neither the ADR nor the code was changed. Everything else matches, including the status of every failure and the 400, 404, 409 precedence in assumption A3 (`PartsReservationService.java:46-56`). Options: edit the ADR to match the code, or swap the two lookups. |
| DSN-02 | Needs Human Decision | `implementation-plan.md:3-8`, workspace Glob, `feature-2-decisions.md:52-56` | T-01 to T-06 are delivered: model, store, service, controller, Angular, and the tests plus verification (`validation-results.md`). I mapped every public backend class and method to an ADR item or plan task myself, and none is untraced. But no developer traceability table exists in the workspace. The hardening that requires it came after this run. Options: accept my mapping, or have `developer-agent` produce the table. |
| DSN-03 | Pass | `server.py:455-471` (limits before any HTTP), `client.py:43,52,57,87-89` (loopback only, no proxy, no redirects, 1 MB cap, no retry), `server.py:419-420` (refund only on definitive or unreachable), `:485-487` (shielded write), `critic.py:165` (200-item cap and fail closed), `server.py:287-293` (brief under 2048 bytes) | Every promise I checked in `tool-design.md` and `security-design.md` exists in code. Logging promises are met trivially because there is no logging. Host-side items (token breaker, confirmation display) are declared unbuilt, not claimed. |
| DSN-04 | Pass | `dto/ReservationView.java:8-9`, `PartView`, `models.py:8-32`, `server.py:381-382,423-428`, `critic.py:171-173`, `tools/parts-stock-tool.md:34-67` | Field names and types match across the backend views, the Python models and the contract: `id`, `jobId`, `partId`, `partName`, `quantity`, `status`, `createdAt`. Statuses are 201, 400, 404 and 409 with `{message}`. Caveat: `ContractShapeTest` uses its own `ObjectMapper`, and the live smoke (G10) is still pending, so `createdAt` against the Boot-configured mapper is not live-confirmed. |
| DSN-05 | Pass | `pipeline/stages.json:3-59`, `.claude/agents/pipeline-coordinator.md:4`, `.claude/agents/*` (Glob) | The stage owners are `ba-agent`, `architect-agent`, `design-review-agent`, `developer-agent`, `qa-agent` and `review-agent`. All are in the Coordinator's `Agent(...)` list and each has an agent file. |
| RM-01 | Fail | `risk-assessment-report.md:54` (C-3, "Loopback-only"), `application.properties:1-5`, `client.py:43` | The C-3 mitigation names "Loopback-only" for the no-auth gap on the MCP server or backend. Only the MCP client's outbound URL is restricted to loopback. The backend sets no `server.address`, so Spring Boot's default listens on all interfaces. The claimed mitigation is therefore not in code for the backend. The other spot-checks held. T-1 and T-3 (screen and atomic stock check), B-1 (caps) and C-1 (no log, no echo) are all in code, and G1 (lock mutation) is recorded as run. |
| RM-02 | Fail | `risk-assessment-report.md:76,97` against `validation-results.md:10-11` | G9 and section 7 say MCP 91, backend 71, pipeline and memory 28. The current numbers are MCP 95 and backend 103. G10 is correctly shown as PENDING. |
| RM-03 | Pass | `risk-assessment-report.md:10,81-93` | The verdict is conditional GO for mock and NO-GO for production, and it matches this target. Blockers 1-5 are listed open and none is claimed closed. G10 is shown as pending. |

## Needs human decision

- **AC-08:** The B3 and B4 additions are beyond the spec's story and plan.
  - Additions: the availability endpoint, the MCP server and its critic, and `jobNotes`.
  - Options: (a) accept them as separately approved sessions and record that in the spec, or (b) split them into their own feature spec.
- **SEC-05:** Technician names in the brief.
  - Options: accept them, or switch to ids only.
- **SEC-07:** Three open points.
  - Points: human confirmation that nothing in the repo enforces, the omission bypass, and the unauthenticated direct REST path.
  - Options: accept for mock and record it, restrict agent tools or add a hook, or move the critic checks into the backend.
- **CMP-01:** Whether the MCP availability read counts as a Feature 2 source.
  - Options: decide it does not, or move the availability tool out of Feature 2.
- **CMP-06:** Re-confirm the verification gate for the C1 evidence and record the review gate. Optionally record the B3 and B4 design approvals.
- **DSN-01:** The ADR/code order of the job and part lookups.
  - Options: change the ADR text, or change the code order.
- **DSN-02:** No developer traceability table for this run.
  - Options: accept my own mapping, or have `developer-agent` produce the table.

## Failures

- **QL-02** (duplicated job loading and quantity rule): The Angular `PartsReservationService.getAllJobs()` re-implements `TechnicianService`'s calls, and the quantity at-least-1 check exists in two places.
  - Smallest change: have `PartsReservationService` call `TechnicianService`, and drop the service-level `quantity < 1` check or have it call the DTO rule.
- **QL-03** (dead CORS property): `serviceforge.cors.allowed-origin` is never read.
  - Smallest change: read it in `corsConfigurer` with `@Value`, or delete it and fix the comment.
- **QL-04** (stale counts and comments): `verification-report.md:9` and `risk-assessment-report.md:76,97` carry old counts, and the properties comment and the contract wording contradict the code.
  - Smallest change: update the numbers to 103 and 95, fix the comment, and reconcile `parts-stock-tool.md:10-11` with `tool-design.md:63-66`.
- **QL-06** (unbounded `job_locks` and `reservations`): Both grow with caller-chosen input and are never trimmed.
  - Smallest change: create the lock only after the critic's job-exists read succeeds and drop it when idle, or use a `WeakValueDictionary`. Add a documented cap or an accepted-risk note for the backend reservation list.
- **SEC-04** (echo of raw input): Two 404 messages return uncapped caller input.
  - Smallest change: truncate to roughly 80 characters at `PartsReservationController.java:72` and `CreateReservationRequest.java:57`, or use a fixed message.
- **SEC-06** (CORS hardcoded, property ignored, untested): The documented origin setting has no effect.
  - Smallest change: wire the property into `allowedOrigins`, drop the unused methods, and add a test that an unlisted `Origin` on `release` gets 403.
- **SEC-11** (floating CI references): Major-tag actions, `ubuntu-latest` and `setuptools>=68` are floating.
  - Smallest change: pin actions to commit SHAs, pin the runner image and setuptools, and add a version-age note for Spring Boot 3.2.5 and Angular 17.
- **RM-01** (claimed loopback-only mitigation not in code): The backend listens on all interfaces.
  - Smallest change: add `server.address=127.0.0.1` to `application.properties`, or reword C-3.
- **RM-02** (stale measured numbers): The risk report predates C1.
  - Smallest change: update G9 and section 7 to 95, 103 and 28.

## Totals

- Pass: 23
- Fail: 9 (QL-02, QL-03, QL-04, QL-06, SEC-04, SEC-06, SEC-11, RM-01, RM-02)
- Needs Human Decision: 7 (AC-08, SEC-05, SEC-07, CMP-01, CMP-06, DSN-01, DSN-02)
- Items: 39

## Recommendation

**No-Ship.** Nine items fail (QL-02, QL-03, QL-04, QL-06, SEC-04, SEC-06, SEC-11, RM-01, RM-02). The core Feature 2 story is sound: AC-01 to AC-07 pass, and SEC-10 passes (the stock check and write happen under one lock). The failures are mostly cheap to close. They are the ignored CORS property with no test, the uncapped input echoes, the stale reports, the floating CI pins, the unbounded structures, and an inaccurate loopback claim.

The code is not production-ready. The production blockers in `risk-assessment-report.md:85-91` stay open: no authentication, no audit log, notes supplied by the agent, no host-side confirmation display and no global quota. In addition, the B4 live smoke (G10) has not run, and the CI workflow has not run.

Recommendation only: a human owns the ship decision.

STATUS: DONE

---

## Coordinator verification of run 1 (added after the agent returned)

Spot-checked by direct reads and greps, not by the agent's narrative:

| Finding | Check | Result |
|---|---|---|
| QL-03, SEC-06 | `grep` for `allowed-origin`, `@Value` in `backend/src/main` | Confirmed: the property is only declared (`application.properties:5`); CORS is hardcoded at `ServiceForgeApplication.java:22` |
| SEC-04 | read `PartsReservationController.java:70-73`, `CreateReservationRequest.java:55-58` | Confirmed: `e.getValue()` and `partId.asText()` are concatenated into 404 messages with no cap |
| RM-01 | read `application.properties` | Confirmed: no `server.address`; only `server.port=8080` |
| RM-02, QL-04 | read `risk-assessment-report.md:76,97`, `verification-report.md:9`, `validation-results.md:8-12` | Confirmed: 91/71 and 54 versus 95/103 now |
| SEC-11 | read `c1-verify.yml` | Confirmed: `@v4`/`@v5` tags and `ubuntu-latest` |
| QL-06 | read `server.py:307,389` | Confirmed: `job_locks.setdefault(job_id, ...)` with no eviction |

Not independently verified: QL-02 (duplicate Angular loading), the exact line numbers inside Pass rows, and the agent's recollection that Spring Boot 3.2.x and Angular 17 are past support (stated by the agent as not in the repo).

Notes for the human: the review used the working tree at commit 678f070, which also holds the uncommitted C2 files. CMP-06's "review stage has no state entry yet" is expected, because Feature 2's run state predates the `review` stage.

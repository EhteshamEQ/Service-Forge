| Agent | Assigned work | Input needed | Output produced | Handoff to |
|---|---|---|---|---|
| BA / Requirements | Define the feature and acceptance criteria | Feature intent and repository context | Approved Feature 2 spec | Coordinator |
| Coordinator | Route stages, check artifacts, control review loop and human gates | BA spec and stage outputs | Handoff status and approval request | Architect, Reviewer, Human |
| Architect | Generate or revise the architecture decision; after human design approval, derive the implementation plan from the approved ADR | BA spec, prior decisions, review findings; approved ADR for the plan | `architecture-adr.md`; then `implementation-plan.md` | Design Reviewer |
| Design Reviewer | Independently challenge the ADR; later check the plan against the approved ADR | Requirements, ADR and prior decisions; plan and approved ADR | `design-review.md`, `plan-check.md`, Ready/Needs changes | Coordinator, then Architect if needed |
| Build / Developer | Implement only the named plan task(s), strictly per the approved design; stop and flag where the design is silent | Approved ADR, plan task(s) and requirements | Feature code, traceability table and FLAGS | Test agent |
| Test / QA (`qa-agent`) | Verify behavior against requirements; write tests for the plan's gaps and capture real results | Requirements, code and `test-plan.md` | New tests, `validation-results.md` with AC mapping and verbatim output | Human approver |

## Execution order and approvals

BA -> Coordinator -> Architect -> Design Reviewer -> (revision loop to Architect, maximum
three rounds) -> human design approval -> Architect (planning) with Design Reviewer plan check ->
Build -> Test -> human test-result approval.
The Coordinator cannot convert an agent's `Ready` result into human approval. Missing
requirements or repeated review failure stop the pipeline for human direction.
The plan is derived after design approval, not alongside the ADR, because a plan drafted next to
the ADR goes stale when the review changes the ADR.

## Journal (DRAFT: rewrite in your own words before you submit)

Designing the agents showed me that the hard part is not what each agent does but what it must refuse to do and who is allowed to approve. Keeping the reviewer independent of the architect,
and putting a human between "Ready" and "build", made the pipeline slower but made every handoff checkable. I first treated the plan as part of the design and it went stale when the review changed
the ADR, which taught me to give the plan its own owner and derive it from the approved design. Next time I would write each agent's inputs, tools and refusals before its happy path.

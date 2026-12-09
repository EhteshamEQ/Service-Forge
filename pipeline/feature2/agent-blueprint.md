| Agent | Assigned work | Input needed | Output produced | Handoff to |
|---|---|---|---|---|
| BA / Requirements | Define the feature and acceptance criteria | Feature intent and repository context | Approved Feature 2 spec | Coordinator |
| Coordinator | Route stages, check artifacts, control review loop and human gates | BA spec and stage outputs | Handoff status and approval request | Architect, Reviewer, Human |
| Architect | Generate or revise the architecture decision | BA spec, prior decisions, review findings | `architecture-adr.md` | Design Reviewer |
| Design Reviewer | Independently challenge the ADR | Requirements, ADR and prior decisions | `design-review.md`, Ready/Needs changes | Coordinator, then Architect if needed |
| Build / Developer | Implement only the human-approved design | Approved ADR, plan and requirements | Feature code | Test agent |
| Test | Verify behavior against requirements | Requirements, code and test plan | Test results with AC mapping | Human approver |

## Execution order and approvals

BA -> Coordinator -> Architect -> Design Reviewer -> (revision loop to Architect, maximum
three rounds) -> human design approval -> Planner/Build -> Test -> human test-result approval.
The Coordinator cannot convert an agent's `Ready` result into human approval. Missing
requirements or repeated review failure stop the pipeline for human direction.

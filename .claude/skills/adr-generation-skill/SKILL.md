---
name: adr-generation-skill
description: Use after approved feature requirements are ready to create or revise a concise, traceable architecture decision record.
---

# ADR Generation Skill

## Purpose

Turn approved feature requirements into an explainable architecture decision. This skill is
for the Architect agent; it does not implement application code or approve its own design.

## Required inputs

- BA-generated requirements/specification, including scope, acceptance criteria and edge cases
- Existing architecture and relevant prior decisions under `pipeline/decisions/`
- Design-review findings when revising an ADR

If requirements are missing or a decision materially changes scope, stop and ask the
Pipeline Coordinator to obtain human clarification. Do not silently invent policy.

## Method

1. Read the requirements and name the user need, invariants, dependencies and out-of-scope work.
2. Identify the consequential architectural decision that should be made before implementation.
3. Use one ADR for the central choice by default. Write separate ADRs only for independent,
   consequential decisions that need separate future status or reversal; do not split one
   decision into multiple documents for appearance.
4. Compare at least one viable alternative and explain why it was chosen or rejected.
5. State the risk, mitigation, data flow, relevant interface/components and what must remain
   unchanged.
6. Make every claim traceable to a requirement or committed decision. Mark assumptions and
   unresolved decisions explicitly.
7. When revising, read the configured design-review artifact, address each finding, and explain
   any finding not accepted. The Design Reviewer owns the review file; do not rewrite it.
8. Produce a concise ADR appropriate to the decision; keep it brief unless the feature needs
   more detail.

## Required ADR shape

```markdown
# Architecture Decision Record — <Feature>

## Context
<Need, system context, constraints and the concrete risk.>

## Decision
<Chosen design, data flow and protected operation.>

## Reason
<Why it meets the requirements better than the named alternative.>

## Impact
<Consequences, risks, mitigations, assumptions and unresolved questions.>
```

Include the fields and invariants demanded by the requirements. Do not introduce persistence,
external services, or other features unless the requirements explicitly include them.

## Output

Write the ADR to `<workspace>/architecture-adr.md`, where the workspace (`pipeline/<feature-id>/`) is supplied
by the Pipeline Coordinator (see "Feature workspace layout" in `pipeline/orchestration.md`). Never write to
another feature's workspace, and never overwrite an existing ADR in `create` mode. Do not edit application source,
requirements, implementation plans, or the design-review artifact.

## Completion check

- Decision answers a real requirement and is understandable to a developer.
- The decision and its key consistency/safety invariants are explicit.
- At least one alternative and one risk/mitigation are documented.
- No scope or policy has been invented.
- The Pipeline Coordinator can hand the ADR to the independent Design Reviewer.

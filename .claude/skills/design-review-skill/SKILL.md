---
name: design-review-skill
description: Use to challenge an architecture ADR against approved requirements before implementation and write a concise review artifact.
---

# Design Review Skill

## Purpose

Challenge the architecture before code exists. Reviewers are independent: they write findings
but do not edit the ADR or implement a fix.

## Inputs

- BA requirements/specification
- `architecture-adr.md`
- Relevant prior decisions and project constraints

If a required input is missing, record the gap and ask the Pipeline Coordinator to stop for
clarification.

## Review method

1. Trace the decision to the requirements and acceptance criteria.
2. Ask whether the design can satisfy the stated user journey and constraints.
3. Identify at least two concrete weaknesses, assumptions, or failure cases.
4. Propose at least one improvement and explain the expected benefit.
5. Consider one alternative. Accept or reject it with a reason and scope impact.
6. Name the riskiest decision and the hardest test that could falsify it.
7. Check whether the design invents out-of-scope behavior.
8. End with exactly one status: `Ready` or `Needs changes`, with a short reason.

## Required output shape

Write to the review-artifact path supplied by the Pipeline Coordinator:

```markdown
# Design Review — <Feature>

**Reviewer:** <agent/peer>

## Decision
**Approve:** <what is clear and meets the requirement>

## Findings
- <weakness/assumption 1 and impact>
- <weakness/assumption 2 and impact>

## Improvement
- **Improve:** <specific ADR change>

## Alternative considered
- **Alternative:** <option>
- **Disposition:** <accept/reject and why>

## Riskiest decision
<decision and the test that challenges it>

## Outcome
**Ready** — <reason>
```

## Independence rule

Do not modify the ADR, implementation plan, requirements or source code. Return findings to the
Pipeline Coordinator, who sends them to the Architect for revision. Re-review the revised ADR
as a new `## Round N` section in the same file (the first review is Round 1); Read the file first and
keep every earlier round word for word. If the spec or ADR is missing, write nothing and report
`STATUS: BLOCKED` with the path.

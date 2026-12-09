---
name: spec-generation-skill
description: Use whenever turning a raw feature intent into a committed feature-spec file under pipeline/features/. This is the BA agent's primary skill — load it before writing any spec.
---

# Spec Generation Skill

## When to use this

Anytime a "develop this feature" instruction arrives with only a one-line intent, and no spec file yet exists for it under `pipeline/features/`.

## The template (must be followed exactly)

```markdown
# Feature N — <Name>

| Field | Value |
|---|---|
| **Status** | Candidate-built / in progress |
| **One-line intent** | <the one sentence that says what this feature does, nothing else> |
| **Depends on** | <a NAMED decision from a specific prior feature's decision log, or "None"> |
| **In scope** | <what this build must do> |
| **Out of scope** | <what it must NOT do: the boundary that keeps it from creeping into the next feature> |
| **Definition of Done** | <an objective, testable checklist: what makes "done" true for this feature only> |

## Artifacts this feature touches
<filled in by the developer agent as it works; QA results are recorded in validation-results.md, not here>

## User stories
- As a <role>, I want <capability> so that <outcome>.

## Acceptance criteria
- **AC-1** <one observable, pass/fail condition>
- **AC-2** ...

## Edge cases
- **EC-1** <input or state that could break it, and the required behaviour>
- **EC-2** ...

## Dependencies on earlier features
<what this feature reads from, and must not change in, a prior feature; or "None">
```

The file is `pipeline/features/feature-<N>-<slug>.md`. That name, without `.md`, is the feature id: the Coordinator creates the run state and workspace as `pipeline/feature-<N>-<slug>/`.

## How to fill in "Depends on" correctly

Do not write "the previous feature" or "Feature N-1" in general terms. Open that feature's file under `pipeline/decisions/` and name the *specific* decision this new feature needs — the same way `pipeline/decisions/feature-1-decisions.md` names the 45-minute travel-buffer decision by value, not just by feature.

## How to fill in "Out of scope" correctly

Ask: what is the next, obviously-related feature someone might be tempted to fold into this one? Name it explicitly as out of scope. This is what keeps two related features (e.g. reserving a part vs. alerting when that part runs low) from silently becoming one over-scoped build.

## How to fill in "Definition of Done" correctly

Every item must be something the qa agent could write one test against. If an item can't be phrased as a pass/fail check, it isn't ready to go in the spec yet — ask a clarifying question instead of guessing.

## Acceptance criteria and edge cases

Number them `AC-n` and `EC-n` and never renumber: the ADR, the plan, the tests and the validation results all cite these ids. Every criterion must be observable (a response, a state change, a refusal that leaves state unchanged), and every Definition-of-Done item must be covered by at least one criterion or edge case. If the intent is too thin to write at least one criterion, stop and report `STATUS: BLOCKED` with your questions rather than inventing behaviour.

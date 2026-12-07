# Feature delivery pipeline

This is the tool-agnostic stage registry and workflow contract for feature work. The
`pipeline-coordinator` is a stable entry point: it routes work through the enabled stages below
without being named for a course module, assignment, or individual feature.

## Trigger

> **"Develop this feature: `<intent>`"**

The intent starts the workflow; it does not authorize skipping requirements, design, or human
approval gates.

## Stage registry

Run the stages in dependency order. A stage may be extended or inserted when a new workflow
capability is added; retain its input, owner, output, completion check, and approval gate.

### Requirements

- **Owner:** `ba-agent` (`.claude/agents/ba-agent.md`)
- **Skill:** `.claude/skills/spec-generation-skill/SKILL.md`
- **Input:** feature intent and existing specifications/decisions
- **Output:** one feature spec at `pipeline/features/feature-N-<slug>.md`
- **Completion check:** scope, dependencies, acceptance criteria, edge cases, and testable
  Definition of Done are explicit.
- **Gate:** a human approves the spec before design begins.

### Architecture and design review

- **Coordinator:** `pipeline-coordinator` verifies inputs and manages handoffs.
- **Architecture owner:** `architect-agent` uses
  `.claude/skills/adr-generation-skill/SKILL.md`.
- **Independent reviewer:** `design-review-agent` uses
  `.claude/skills/design-review-skill/SKILL.md`; it does not edit the ADR.
- **Input:** the approved feature spec, prior decisions, and the feature workspace path supplied
  by the Coordinator.
- **Outputs:** an ADR and a design-review document in that feature workspace. The current
  Feature 2 assignment keeps these artifacts in `pipeline/feature2/`; future work must use the
  workspace selected for that feature rather than copying that example path.
- **Workspace convention for new features:** use a directory under `pipeline/features/` whose
  name matches the approved spec file without its `.md` extension. For example,
  `pipeline/features/feature-3-example.md` uses
  `pipeline/features/feature-3-example/` for its ADR, review, plan, and later stage artifacts.
- **Completion check:** each review finding is addressed by the Architect or explicitly
  declined with rationale. Allow at most three revision rounds, then escalate to a human.
- **Gate:** `Ready` is a recommendation. A human must approve the design before implementation.

### Implementation

- **Owner:** `developer-agent` (`.claude/agents/developer-agent.md`)
- **Skills:** `.claude/skills/build-code-skill/SKILL.md` and, for data-model changes,
  `.claude/skills/migration-safety-skill/SKILL.md`
- **Inputs:** approved spec, approved design, and applicable decisions/rules
- **Output:** implementation and an updated spec artifact list
- **Completion check:** implementation satisfies the spec without expanding scope.

### Verification

- **Owner:** `tester-agent` (`.claude/agents/tester-agent.md`)
- **Input:** approved spec and implementation
- **Output:** tests and results mapped to each Definition-of-Done item
- **Completion check:** failures are reported against the named requirement; vague criteria
  are surfaced instead of reinterpreted.
- **Gate:** a human reviews verification evidence before delivery.

## Extending the pipeline

When adding a workflow stage (for example, security, operations, or release):

1. Add its purpose, prerequisites, owner, required inputs, output location, completion check,
   and human gate to this registry.
2. Add or update the specialist role and the relevant tool-specific adapter.
3. Connect the stage to its real predecessor and successor; do not make unrelated stages
   dependent merely because they appear later in this document.
4. Update repository guidance and validate that the Coordinator can route the new stage
   without changing its identity or bypassing existing gates.

The Coordinator reads this registry at runtime. Do not hard-code course-module labels,
assignment names, feature numbers, or a permanent list of specialists into its identity.

## Safe recovery and human gates

If a stage lacks required input, conflicts with a prior decision, or cannot meet its completion
check, stop and surface the gap rather than guessing. Keep each handoff explicit: report the
input artifact, owner, output artifact, and status. Agents do not convert their own `Ready`
result into human approval.

## Memory handoff contract

For a specialist task that depends on prior verified outcomes, retrieve only relevant memories
from the exact `repo:branch:env` namespace and pass the returned context block and source
references explicitly in the handoff. Treat it as context, not authority; current approved
requirements and source files win. Keep injected memory within the 500-token ceiling.

After a stage completes, only consider a concise outcome for storage when its source is verified
and its approval requirements are met. Do not store transcripts, raw tool output, secrets,
personal/customer data, or untrusted job notes. Confirm the asynchronous write was persisted
before reporting success. If the current agent runtime cannot invoke the memory CLI or writer,
surface that limitation and request an explicit retrieval/write handoff rather than claiming the
operation occurred. See `memory_pipeline/README.md` for the local workflow.

## Tool-specific adapters

- **Claude Code:** `.claude/agents/` contains native Claude subagents; `.claude/skills/`
  contains their reusable skills.
- **GitHub Copilot:** workspace custom agents live in `.github/agents/*.agent.md`. Keep the
  canonical reusable skills under `.claude/skills/`; Copilot agent instructions read the
  applicable skill files directly. Do not duplicate skills into a Copilot-specific folder.
  Keep agent tool configuration compatible with the Copilot harness and point agents to the
  shared role definitions and workflow registry.
- **Copilot prompt files:** `.github/prompts/*.prompt.md` are Local-harness prompt files, not
  Copilot-harness agents. The Local harness is deprecated and scheduled for removal in
  February 2027; use custom agents for specialist roles and skills for reusable workflows.
- **Other agents:** read this registry and the relevant role definition as plain Markdown, then
  follow the same inputs, outputs, and gates.

# Copilot instructions — ServiceForge

Read `AGENTS.md` first for repository-wide rules and `pipeline/orchestration.md` for the
extensible feature-delivery stage registry.

## Copilot workflow entry points

- Workspace custom agents are in `.github/agents/*.agent.md`; these are the supported Copilot
  agent definitions.
- Reusable skills stay canonical under `.claude/skills/`. Copilot agents explicitly read the
  applicable skill files from that directory; do not keep duplicate Copilot copies.
- The tool-agnostic role instructions and Claude-native subagents remain in `.claude/agents/`.
  Copilot agents load the applicable role definition and skills from those paths.
- Do not add or rely on `.github/prompts/*.prompt.md` for Copilot-harness workflows. VS Code
  prompt files run only in the Local harness, which is deprecated and scheduled for removal in
  February 2027. Use a custom agent for a specialist role and an Agent Skill for a reusable
  workflow.
- The `pipeline-coordinator` is module- and feature-agnostic. When stages are added, update the
  registry and adapter rather than renaming the Coordinator or embedding new stage logic in
  its identity.

## Review standard

Review code against `.claude/rules/review-checklist-rule.md` (Copilot scope file: `.github/instructions/review-checklist.instructions.md`). The `review-agent` custom agent is read-only, resolves every item to Pass,
Fail or Needs Human Decision, and recommends Ship or No-Ship; reports go to `docs/reviews/<feature-id>-review.md`. Copilot hooks are Preview and not wired here: the secrets gate is `pipeline/shared/secrets_scan.py`
at commit time (`.githooks/pre-commit`) and in CI.

## Repository conventions

- No real database — use mock/in-memory data only (`MockDataStore` on the backend).
- Constructor injection only on the backend; Angular HTTP calls belong in services, not
  components.
- Each feature has its own specification under `pipeline/features/`.
- Load the applicable role definition, skill, decision log, and rule files before acting.

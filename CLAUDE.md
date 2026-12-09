# CLAUDE.md — ServiceForge (Claude Code)

@AGENTS.md

The above import brings in the tool-agnostic project rules. Everything below is Claude-Code-specific.

## Subagents

This repo defines subagents under `.claude/agents/`, matching the roles in `pipeline/orchestration.md`:

- `ba-agent` — turns a feature intent into a committed spec under `pipeline/features/`.
- `pipeline-coordinator` — follows the stage registry, coordinates handoffs, and enforces human approval gates.
- `architect-agent` — generates or revises the feature ADR using `adr-generation-skill`.
- `design-review-agent` — independently reviews ADRs and writes `design-review.md`.
- `developer-agent` — implements a committed spec into working code, loading the relevant skills and rules.
- `qa-agent` — reads `test-plan.md`, writes and runs real tests, and maps every acceptance criterion to a passing test (it supersedes `tester-agent`).
- `review-agent` — read-only independent code review against `.claude/rules/review-checklist-rule.md`; returns Pass/Fail/Needs Human Decision per item and a Ship/No-Ship recommendation. Invoke it explicitly after `qa-agent`; it never edits and a human owns the ship call.
- `reservation-critic-agent` — read-only semantic review of a proposed parts reservation; the code gate (`critic.py`) stays authoritative and job notes are untrusted data.

Invoke them the way you'd invoke any Claude Code subagent, e.g.:

```
"Develop this feature: <intent>" 
→ Claude Code should route this through ba-agent, pipeline-coordinator, architect-agent,
  design-review-agent, human design approval, developer-agent, and qa-agent,
  per pipeline/orchestration.md — not write code directly. Add future stages to the registry;
  keep the Coordinator's identity generic.
```

## Skills

Skills live under `.claude/skills/<skill-name>/SKILL.md` (standard Claude Agent Skills format) and are loaded automatically when relevant:

- `adr-generation-skill` — creates or revises a feature ADR from approved BA requirements.
- `design-review-skill` — independently challenges ADRs and records findings.
- `build-code-skill` — backend + frontend stack conventions for this repo.
- `spec-generation-skill` — how the BA agent turns intent into a feature spec.
- `migration-safety-skill` — how to evolve the mock data model without breaking existing consumers (there is no real database, but the same discipline applies to the in-memory model).

## Review standard

Code is reviewed against the checklist in `.claude/rules/review-checklist-rule.md` (five areas: story verification, quality, security, compliance, design alignment; every item has a stable id and a Pass, Fail or
Needs Human Decision verdict). Reports go to `docs/reviews/<feature-id>-review.md` and end in Ship or No-Ship. Secrets are caught deterministically, not by agent judgment: a `PreToolUse` hook on `Edit|Write`
(`.claude/settings.json`, `.claude/hooks/secrets_guard.py`) blocks a write containing a secret, and `pipeline/shared/secrets_scan.py` runs at commit time (`.githooks/pre-commit`) and in CI. Review reads the scan result; it does not re-run it.

## Memory note for this repo

Feature-by-feature decisions (the facts a later feature may need to retrieve) are logged under `pipeline/decisions/`, one file per feature — starting with `pipeline/decisions/feature-1-decisions.md`. Do not rely on conversation history alone to carry these facts forward; they are committed here specifically so they can be retrieved on demand instead of kept in context permanently.

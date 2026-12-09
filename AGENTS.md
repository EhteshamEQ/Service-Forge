# AGENTS.md — ServiceForge

This file is the entry point any coding agent (Claude Code, GitHub Copilot, Codex CLI, or equivalent) should read first when working in this repository. It is intentionally tool-agnostic — every tool-specific file in this repo (`.claude/`, `.github/`) points back to it and to `pipeline/orchestration.md`.

## What this repo is

**ServiceForge** is a Field Service Management platform: work orders, technician scheduling, parts inventory, a customer portal, SLA tracking, mobile dispatch. This boilerplate ships with **Feature 1 — Technician Availability Calendar** already built, as the worked reference for everything built on top of it.

- **Backend:** Java 17, Spring Boot 3, in-memory mock data (no real database — this is a training boilerplate, not a production system).
- **Frontend:** Angular, calling the backend REST API, mock data end to end.

## How to run it

```bash
# Backend (from /backend)
mvn spring-boot:run          # serves http://localhost:8080

# Frontend (from /frontend)
npm install
npm start                    # serves http://localhost:4200
```

## The one rule every agent follows here

**"Develop this feature" is a standing instruction, not a one-off prompt.** Whenever anyone (human or agent) says "develop this feature: <intent>", the work must go through the pipeline defined in **[`pipeline/orchestration.md`](pipeline/orchestration.md)** — the stages registered in `pipeline/stages.json` (requirements, architecture review, planning, implementation, verification, review), in dependency order, with the relevant skills and rules loaded dynamically. Do not skip straight to writing code.

## Where things live

| What | Where |
|---|---|
| The orchestration pipeline (tool-agnostic, read this first) | `pipeline/orchestration.md` |
| Agent role definitions (Pipeline Coordinator / BA / Architect / Design Reviewer / Developer / QA / Reviewer / Bugfix / Reservation Critic) | `.claude/agents/*.md` — native Claude format, readable as-is by other tools |
| GitHub Copilot custom agents | `.github/agents/*.agent.md` |
| Skills (reusable how-to knowledge) | `.claude/skills/*/SKILL.md` |
| Feature specifications (one file per feature — see the [feature-spec convention](pipeline/features/feature-1-technician-availability.md)) | `pipeline/features/feature-N-<slug>.md` |
| Feature-specific design, planning, review, test and run-state artifacts (one folder per feature, named like its spec) | `pipeline/feature-<N>-<slug>/` (layout table in `pipeline/orchestration.md`) |
| Pipeline-wide documents and scripts that belong to no single feature | `pipeline/shared/` |
| Decisions made while building a feature (what later features must remember) | `pipeline/decisions/feature-N-decisions.md` |
| Decisions about the pipeline itself | `pipeline/decisions/pipeline-decisions.md` |
| Project-wide rules | `pipeline/rules/*.md` — each rule starts with an `Applies to:` line: Grep that line and Read only the rules that match your task |
| Review standard and reports (checklist with stable item ids; Ship/No-Ship report per feature) | `.claude/rules/review-checklist-rule.md`, `docs/reviews/<feature-id>-review.md` |
| Deterministic secrets scan (PreToolUse hook, pre-commit, CI) | `pipeline/shared/secrets_scan.py`, `.claude/hooks/secrets_guard.py`, `.githooks/pre-commit` |
| Local task/assignment notes (not committed) | `tasks/` |

## Coding conventions

- **Backend (Java/Spring Boot):** package-by-layer (`model`, `data`, `service`, `controller`, `dto`); constructor injection, no field injection; REST endpoints return `ResponseEntity<T>`; validation errors return `400` with an `ApiError` body; not-found returns `404` with an `ApiError` body.
- **Frontend (Angular):** one component per screen area under `src/app/`; HTTP calls isolated in `services/`; no business logic in components — components render and delegate.
- **Both:** no real database, no external services — mock/in-memory data only, seeded at startup. Do not introduce a database dependency without an explicit decision recorded in `pipeline/decisions/`.

## Architecture workflow

After the requirements gate, the Pipeline Coordinator follows the stage registry in
`pipeline/orchestration.md`. For the configured architecture stage, the Architect creates or
revises the ADR and an independent Design Reviewer records findings without editing it. The
Coordinator repeats the review cycle as needed, up to three rounds before escalating to a
human. A human must approve the design before implementation starts.

## Cross-tool notes

- **Codex / any AGENTS.md-aware CLI agent:** you're already reading the right file. Go to `pipeline/orchestration.md` next.
- **GitHub Copilot:** see `.github/copilot-instructions.md` and the custom agents in `.github/agents/`.
- **Claude Code:** see `CLAUDE.md` — it imports this file and adds the subagent/skill wiring specific to Claude Code.

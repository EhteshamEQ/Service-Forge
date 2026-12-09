---
name: tester-agent
description: Superseded by qa-agent (Session C1). Kept only so older references resolve; do not dispatch this agent. Use qa-agent for verification.
tools: Read, Grep, Glob
model: inherit
---

# Tester Agent (superseded)

This role is now `qa-agent` (`.claude/agents/qa-agent.md`), which owns the verification stage in `pipeline/stages.json`. It reads `pipeline/feature-2-parts-reservation/test-plan.md`, writes tests only for the plan's gaps,
runs the suites, and reports every acceptance criterion against a passing test with verbatim output.

Do not run tests or write files as this agent. If you were dispatched here by mistake, stop and tell the Pipeline Coordinator to dispatch `qa-agent` instead.

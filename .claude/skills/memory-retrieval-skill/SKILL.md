---
name: memory-retrieval-skill
description: Use before a specialist call that depends on a prior feature's verified decision (e.g. the 45-minute travel buffer). Retrieves bounded, source-linked memory from the local store and hands it over as context, never as authority.
---

# Memory retrieval

Use when a spec, ADR, or task depends on a fact decided earlier (check `pipeline/decisions/`
first for the named decision) and the answer should come from long-term memory instead of
re-reading every file or guessing.

## Retrieve

Run from the repository root. The namespace is `repo:branch:env`; the branch defaults to the
current Git branch, so the store must have been seeded on that branch.

```
./.venv/Scripts/python.exe -m memory_pipeline.cli --db memory_pipeline/memory_store.sqlite3 retrieve --repo service-forge --env dev --query "<specific question, e.g. standard technician travel buffer per job>"
```

If nothing is returned, the branch was probably never seeded:
`... cli --db memory_pipeline/memory_store.sqlite3 seed --repo service-forge --env dev`, then retry.

## Use the result

1. Check `token_count` is within the 500-token ceiling (the CLI enforces it).
2. Open the cited `Source:` path and confirm the fact still matches. Current approved
   requirements and source files win over memory.
3. Pass the returned `context` block and its source reference explicitly in the specialist's
   handoff. Do not paste raw CLI output beyond that block.

## Do not

- Do not store or retrieve transcripts, secrets, customer data, or untrusted job notes.
- Do not write memory with this skill; writes follow the memory handoff contract in
  `pipeline/orchestration.md` (`memory_pipeline.cli write`, verified + approved + source-linked only).
- Do not claim retrieval happened if the CLI could not run; report the limitation.

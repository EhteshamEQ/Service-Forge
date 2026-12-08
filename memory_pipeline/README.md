# ServiceForge local memory pipeline

This module demonstrates source-linked memory for agent workflows. It is separate from the
ServiceForge Java/Angular inventory application: its SQLite database never stores or controls
parts stock or reservations.

## Setup on Windows

Install Python 3.12 or newer, then create the virtual environment and install the tokenizer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r memory_pipeline\requirements.txt
```

If `python` is not on `PATH`, run the installed Python executable by its full path to create
`.venv`; use `.venv\Scripts\python.exe` for the commands below.

## Initialize and seed the store

```powershell
.\.venv\Scripts\python.exe -m memory_pipeline.cli --db memory_pipeline\memory_store.sqlite3 init
.\.venv\Scripts\python.exe -m memory_pipeline.cli --db memory_pipeline\memory_store.sqlite3 seed --repo service-forge --env dev
```

The seed command reads the current Git branch unless `--branch` is supplied. The sample record
is the approved Feature 1 decision that a booked job uses a 45-minute technician travel buffer.
It contains no customer data or conversation transcript.

## Write an approved memory

The CLI accepts only verified, approved, source-linked candidates. Semantic records additionally
require explicit human approval. The flags below are attestations by the caller, not a substitute
for actually checking the source and approval:

```powershell
.\.venv\Scripts\python.exe -m memory_pipeline.cli --db memory_pipeline\memory_store.sqlite3 write `
  --repo service-forge --env dev --type semantic `
  --summary "Feature 1 uses a 45-minute technician travel buffer." `
  --content "Every booked job reserves an additional 45-minute technician travel buffer." `
  --feature-id feature-1 --source-task "Feature 1 scheduling decision" `
  --source-path pipeline/decisions/feature-1-decisions.md `
  --source-excerpt "every booked job reserves not just its own start/end time on a technician's calendar, but an additional 45-minute travel buffer" `
  --source-kind decision_record --verified --approved --human-approved
```

The command waits for the queued write, flushes it, and surfaces persistence errors. Use the
Python `AsyncMemoryWriter.enqueue()` API when the live task must not wait; confirm its future or
call `flush()` before reporting that a memory was saved.

## Retrieve and inject context

```powershell
.\.venv\Scripts\python.exe -m memory_pipeline.cli --db memory_pipeline\memory_store.sqlite3 retrieve --repo service-forge --env dev --query "What Feature 1 travel-buffer decision applies to Feature 2?"
```

Retrieval requires an exact repository/branch/environment match, filters to approved records,
checks the cited repository source, ranks by local vector similarity and recency, and enforces
the 500-token `cl100k_base` ceiling before returning a source-linked context block. The
orchestration contract requires passing this block to the relevant specialist as explicit task
context. Only the Pipeline Coordinator has Bash, so it runs the retrieval (see
`.claude/skills/memory-retrieval-skill/SKILL.md`) and passes the result to specialists as an
explicit handoff rather than assuming automatic invocation.

## Demonstrate write-to-later-read

```powershell
.\.venv\Scripts\python.exe -m memory_pipeline.cli --db memory_pipeline\memory_store.sqlite3 demo --repo service-forge --env dev
```

The demonstration seeds the decision, runs a separate retrieval for a Feature 2 task, and
prints the exact context payload that a later agent call receives. It does not call an external
model. Run the tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s memory_pipeline\tests -v
```

## Store and retrieval contract

- SQLite stores a concise summary, provenance, status, namespace, and a deterministic
  256-dimensional local text vector.
- SQL applies exact scope/status filtering first. Python computes cosine similarity and a
  recency score for the small local corpus.
- This vectorizer is intentionally deterministic and offline; it is not a production semantic
  embedding model.
- The write hook accepts only verified, approved, source-linked events. It rejects raw
  transcripts/stdout, secrets, sensitive content, and untrusted override instructions.
- Writes are queued on a worker thread. Call `flush()` and inspect the returned future before
  claiming persistence succeeded; errors are propagated to the caller.
- Use only synthetic or approved project facts. Memory is context, never authority over current
  requirements, committed rules, or the inventory source of truth.

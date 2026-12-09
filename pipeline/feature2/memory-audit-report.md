# Memory Pipeline Audit

## Result

The local memory pipeline implements a source-verified SQLite write/read round trip. It stores
the approved Feature 1 travel-buffer decision, retrieves it for a later Feature 2 task, and
returns the source citation in an 80-token context block. The Feature 2 inventory application
remains unchanged.

## Design-to-build comparison

| Design requirement | Implementation | Evidence |
|---|---|---|
| Keep memory independent from authoritative application state | A standalone Python package persists memory in SQLite; it does not connect to the Java/Angular inventory application. | `memory_pipeline/store.py`, `memory_pipeline/schema.sql` |
| Scope reads by repository, branch, and environment | Repository/environment are trimmed and case-normalized; branch whitespace is trimmed and branch case is preserved. SQL requires an exact match for all three namespace values and `approved` status. | `MemoryNamespace`, `SQLiteMemoryStore.approved_for_namespace`; namespace-isolation and superseded-record tests |
| Retain only approved, useful, source-linked facts | The writer requires a verified event, approval, supported record/source types, namespace, and a concise excerpt found in a repository file. Semantic facts require explicit human approval. Repeated identical candidates in one namespace/type/feature upsert to the same deterministic ID. | `memory_pipeline/write_path.py`, `memory_pipeline/provenance.py`; approval, source-verification, and idempotence tests |
| Discard raw chatter, secrets, personal contact data, and untrusted instructions | Transcript/stdout/job-note sources are not eligible; heuristic checks reject common credential/override patterns and email/US-phone formats. | `validate_candidate`; rejection tests |
| Persist asynchronously and surface errors | `AsyncMemoryWriter.enqueue()` queues persistence on a worker; its future and `flush()` propagate failures. The CLI waits for completion before claiming success. | Async writer test and CLI write smoke test |
| Retrieve just in time with relevance and recency ranking | The reader filters in SQL, computes deterministic local-vector cosine similarity and recency/importance scores, verifies source excerpts, and returns source-linked context. | `memory_pipeline/read_path.py`; round-trip and source-validation tests |
| Enforce the 500-token ceiling and category allocations | `tiktoken` `cl100k_base` counts the complete payload. The reader enforces an overall maximum of 500, with caps of 200 semantic, 150 episodic, 100 procedural, and 50 provenance tokens; it includes whole records only. | `CATEGORY_TOKEN_CAPS`, `PROVENANCE_TOKEN_CAP`; token boundary and category-cap tests |
| Demonstrate a write followed by a later read | The seed writes the approved 45-minute decision. The demo builds a separate Feature 2 call input containing that fact and citation. | `memory_pipeline/demo_round_trip.py`; CLI output below |

## Verification evidence

Commands run from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s memory_pipeline\tests -v
.\.venv\Scripts\python.exe -m compileall -q memory_pipeline
.\.venv\Scripts\python.exe -m memory_pipeline.cli --db memory_pipeline\memory_store.sqlite3 demo --repo service-forge --branch kata-4-b1-b2 --env dev
```

The test suite passed **11 tests**. The round-trip returned the exact Feature 1 decision and
`pipeline/decisions/feature-1-decisions.md` citation to the later Feature 2 call, with
`token_count: 80`, `tokenizer: cl100k_base`, `received_fact: true`, and
`external_model_called: false`. A separate CLI write-and-retrieve smoke test also completed
successfully at 80 tokens in namespace `service-forge:kata-4-b1-b2:dev`.

The tests cover approved semantic memory, source excerpt verification, rejected unverified and
untrusted candidates, idempotent persistence/provenance, exact namespace isolation,
superseded-record exclusion, category and total token limits, and the later-call round trip.

## Limitations and follow-up boundaries

- The 256-dimensional vectorizer uses deterministic local feature hashing. It is reproducible
  and offline, but is not a semantic embedding model; paraphrase retrieval can be weak.
- SQLite is a local demonstration store, not a multi-host or production memory service.
- Source excerpts are checked against files in the current repository checkout. A commit string
  may be recorded, but the implementation does not fetch or verify Git history by commit.
- Secret and contact-data checks are conservative heuristics, not comprehensive DLP. Only
  synthetic or approved project facts should be written.
- Coordinator instructions now define explicit retrieval/write handoffs. The current agent
  definitions do not provide a shell/CLI tool, so automatic runtime invocation is not claimed;
  the coordinator must receive an explicit context/write handoff or surface that limitation.
- The SQLite database is a reproducible local sample artifact; use the seed command to recreate
  its approved Feature 1 record.

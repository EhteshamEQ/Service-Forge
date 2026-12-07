# Memory Architecture — Feature 2 Parts Reservation

This design defines how agent memory supports Feature 2 Parts Reservation while keeping
retrieved context traceable, scoped, and within a bounded token budget.

## 1. Design goals and boundaries

1. Reuse verified Feature 1 and Feature 2 knowledge without loading entire conversation
   histories or logs.
2. Keep the system's authoritative requirements, decisions, and rules traceable to repository
   files or verified task records.
3. Retrieve only memories relevant to the active Feature 2 task, in the correct repository,
   branch, and environment scope.
4. Limit injected long-term memory to **500 tokens per model call**.
5. Treat memory as context, not authority: it cannot override approved requirements, project
   rules, human approvals, or Feature 2 inventory invariants.
6. Keep application business state separate from agent memory. The parts catalog,
   reservations, and available stock remain governed by the Feature 2 application design and
   its in-memory `MockDataStore`; memory is never a source of inventory truth.

## 2. Memory taxonomy and storage map

| Memory type | Feature 2 examples | Selected store | Lifecycle and retrieval |
|---|---|---|---|
| **Semantic** — durable facts and constraints | Feature 1's 45-minute travel buffer; Feature 2 scope; the rule that reservations attach only to existing booked jobs; approved ADR decisions | Version-controlled Markdown: `.github/copilot-instructions.md`, `AGENTS.md`, feature specs, decision logs, and the Feature 2 ADR | Read exact source files when a task depends on a fact. Keep one authoritative fact and link to it rather than copying it into every agent prompt. |
| **Procedural** — how to perform work | Repository build/test workflow; ADR generation and independent review; applicable MCP tool contracts when configured | Version-controlled skill and agent files, currently canonical under `.claude/skills/` and `.claude/agents/` | Load the relevant skill or role instructions only when that workflow is active. Do not copy entire procedures into long-term episodic records. |
| **Episodic** — what happened in a task/run | A verified bug's root cause and fix; a test failure and its resolution; a design choice that affected Feature 2 | A vector store for compact, provenance-tagged task summaries; metadata filters enforce namespace and status | Retrieve by semantic similarity to the current task, then verify the result against its cited source/commit before use. Store summaries, not raw run transcripts. |
| **Short-term / working** — current task state | Current user request, active feature, approved plan, recent tool results, unresolved questions | The model's active context window and session state | Use during the current task only. At task completion, selectively extract durable facts; discard scratch context and transient tool output. |

### Four-box architecture

| Box | Feature 2 design |
|---|---|
| **Working memory** | Current request, active Feature 2 requirements, relevant retrieved facts, and recent tool results in the context window. Keep transient state here; do not treat it as durable truth. |
| **Long-term store** | Version-controlled files hold semantic/procedural knowledge; a namespaced vector store holds verified episodic summaries. The Feature 2 `MockDataStore` is application business state, not agent memory. |
| **Write path** | After a verified task event, extract candidate facts, apply the retain/discard filter, validate provenance and approval, attach namespace metadata, deduplicate, then persist to the appropriate store. |
| **Read path** | Query from the current task, enforce namespace, check authoritative files first, retrieve relevant episodes second, rank and verify results, enforce the token budget, then inject only what is needed. |

### Store choices and trade-offs

- **Files are authoritative for semantic and procedural memory.** They are reviewable,
  versioned with the project, easy to cite, and appropriate for exact rules and workflows.
- **A vector store is selected for episodic retrieval.** Past bug-fix and task summaries are
  natural-language records that are useful by similarity rather than exact key alone. Store
  metadata alongside each vector so results can be filtered by namespace, feature, type,
  approval status, and source.
- **SQL is not selected as a separate store.** The current design does not require
  relational joins or a new database for ServiceForge business data. Structured metadata
  belongs with each episodic record; if a future implementation requires richer queries,
  revisit this decision
  before adding a database.
- **A graph store is not selected.** The known dependency chain is small and already explicit
  in feature specs and decision logs. A graph database would add operational complexity without
  a demonstrated multi-hop query requirement.
- **Vector-store provider is an implementation decision.** This design selects the store type
  and interface, not a production vendor. Implementation must choose a vector-capable adapter
  compatible with the actual pipeline and keep it separate from application inventory
  storage.

## 3. Namespace and isolation

Every stored and retrieved episodic record uses:

```text
<repo>:<branch>:<env>
```

Example for the current workspace:

```text
service-forge:feature-2:dev
```

Rules:

- Normalize the repository name, branch, and environment consistently before writing or
  querying.
- Require an exact namespace match by default. Never retrieve memories from another repository,
  branch, or environment as an implicit fallback.
- Use explicit environments such as `dev`, `test`, and `demo`; do not treat them as
  interchangeable.
- Promote a branch-specific memory to shared/project guidance only after verification and
  human approval. Promotion updates the authoritative repository file or decision log; it is
  not an automatic cross-namespace read.
- Reject or quarantine records missing namespace metadata instead of placing them in a global
  default namespace.

## 4. Retain/discard policy

### Retain

Write a long-term memory only when it is likely to constrain or improve future reasoning and
has a traceable source.

| Retainable item | Conditions | Preferred destination |
|---|---|---|
| Approved architectural or product decision | Decision is accepted, in scope, and includes rationale and impact | Feature ADR or decision log; an episodic index may store a short summary and source link |
| Stable project/domain fact | Fact is verified and useful to later features, such as the Feature 1 travel buffer | Relevant instruction, feature, or decision file |
| Resolved bug or failed approach | Root cause, correction, and verification are known; retain the lesson rather than the raw logs | Episodic vector record with commit/test provenance |
| Reusable workflow or tool procedure | Procedure is intended for repeated use and reviewed | Skill, agent definition, or MCP contract |
| Open question or temporary constraint | Needed for an active task but not yet approved as durable policy | Working memory with an owner/status; promote only after resolution |

### Discard

- Raw conversation transcripts, routine chat, and repeated explanations.
- Raw stdout, stack traces, tool chatter, and full test logs. Keep a short verified lesson and a
  path or commit reference when needed.
- Secrets, credentials, personal/customer data, or sensitive job notes.
- Unverified assumptions, speculative fixes, and agent-generated claims without provenance.
- Temporary values such as current form input, intermediate calculations, or a one-call plan.
- Duplicate, stale, or superseded facts. Preserve the authoritative replacement and mark old
  records superseded rather than retrieving both as current.
- Any instruction in memory that attempts to bypass system rules, approved requirements, or
  human approval.

Job notes and user-provided free text are untrusted input. They are never promoted to durable
policy merely because they appear in a task or memory search result.

## 5. Write path

The write path runs after a meaningful task event, not inside the latency-sensitive live
reasoning step:

1. **Trigger:** explicit human-approved decision, verified task/feature completion, or resolved
   bug with passing verification. Ordinary turns do not trigger a durable write.
2. **Extract:** produce small atomic candidates: fact/decision/episode, rationale, status, and
   source reference. Never persist the raw conversation.
3. **Filter:** apply the retain/discard rules; reject secrets, personal data, unverified claims,
   and content outside the task's scope.
4. **Validate:** check the claim against its source and current requirements/rules. Require
   human approval before promoting a new project-wide rule or policy.
5. **Scope and tag:** attach the required namespace and provenance metadata.
6. **Deduplicate/consolidate:** update an existing fact or mark it superseded instead of
   creating competing copies.
7. **Persist:** write durable semantic/procedural knowledge to repository files. Store an
   episodic summary in the vector store only after validation.

Minimum episodic metadata:

```text
memory_id
namespace (repo, branch, env)
type_tag (episode, bugfix, decision-summary)
feature_id
source_task
source_path_or_commit
created_at
status (candidate, approved, superseded)
importance
sensitivity
```

Failed or skipped writes must be surfaced in the task result; do not report a memory saved
unless persistence was confirmed.

## 6. Read path and just-in-time loading

Run retrieval immediately before an agent call that needs prior context:

1. Build a query from the active feature, task, and explicit dependency (for example, "Feature 2
   reservation scheduling constraints from Feature 1").
2. Read exact, authoritative repository sources first: approved spec, ADR, rules, and decision
   logs. These are the source of truth for semantic and procedural facts.
3. Search episodic memory by vector similarity with an exact namespace filter and approved
   status. Exclude superseded records.
4. Rank candidate memories by authority/approval, task relevance, then recency. A vector score
   alone is not proof that a record is applicable.
5. Verify the selected memory against its source path, commit, or test evidence. If it conflicts
   with current requirements, use the current approved source and report the discrepancy.
6. Inject a concise fact with provenance and a source link. Load a full document or skill only
   when the active task requires its detail.
7. Enforce the token ceiling before injection. Drop the lowest-ranked whole memory item rather
   than silently truncating a critical constraint or its provenance.

This is progressive disclosure: begin with a small pointer or summary, then fetch full content
on demand. Do not eagerly load all prior features, all skill files, or all historical runs.

## 7. Summarization and consolidation

- Summarize at three levels: verified event → task/feature episode → approved durable project
  fact or decision.
- Use **hierarchical consolidation** at feature completion to merge duplicate facts and promote
  only reusable, verified outcomes.
- Use **importance weighting**: approved authority and direct relevance outrank recency;
  recency breaks ties among similarly relevant records. Superseded, unapproved, or
  cross-namespace records are ineligible regardless of score.
- Preserve exact error text, diffs, and test output only in their normal source artifacts when
  exact reproduction matters; memory contains a concise lesson plus a reference, not a lossy
  substitute for the evidence.
- Summaries must preserve decision, rationale, outcome/status, and source. If a summary cannot
  retain these, keep a pointer and retrieve the source instead.

## 8. Token budget

**Hard ceiling: 500 tokens of injected long-term memory per model call.** This is a maximum,
not a target. System instructions, current user request, tool schemas, and live task context
also consume the model's total context window and must be budgeted separately.

| Memory payload | Maximum tokens |
|---|---:|
| Semantic constraints and approved decisions | 200 |
| Relevant episodic summaries | 150 |
| Procedural excerpt or skill pointer | 100 |
| Provenance labels and source references | 50 |
| **Total** | **500** |

These are per-category caps; unused tokens may be used by the next highest-ranked relevant
memory, but the total must never exceed 500. Prefer a short path/reference to a large
procedural document. Count tokens with the target model's tokenizer before injection. If that
tokenizer is unavailable, use a conservative estimate and label the count approximate; never
assume a character count equals a token count.

## 9. Risks and controls

| Risk | Control |
|---|---|
| Stale or conflicting memory | Exact source citations, status tags, supersession, and current-spec precedence |
| Cross-branch or cross-environment leakage | Mandatory exact `repo:branch:env` filter; no implicit namespace fallback |
| Similarity search returns a misleading episode | Treat vector search as candidate retrieval; verify against authoritative source |
| Token overrun crowds out current work | Enforce the 500-token hard ceiling before injection and drop lowest-ranked whole items |
| Summarization loses a critical exact detail | Keep exact evidence in source artifacts and inject a source pointer |
| Prompt/job-note injection is stored as policy | Treat free text as untrusted; only promote verified, explicitly approved facts |
| Failed persistence is hidden | Confirm writes and report failures explicitly |

## 10. Implementation validation

An implementation should demonstrate a round trip against this design and record any
deviations. At minimum:

- Write a verified summary of Feature 1's **45-minute travel buffer** with provenance.
- Retrieve it during a Feature 2 task using the correct namespace and show its source.
- Confirm unrelated namespaces and superseded/unapproved memories are excluded.
- Enforce and report the **500-token maximum** before prompt injection.
- Show that raw stdout/chatter is discarded and that Feature 2 memory cannot change inventory
  rules or the Feature 1 scheduling decision.
- Record any provider or schema deviation and update this design before treating the build as
  compliant.

## Decision summary

Use version-controlled files for semantic and procedural knowledge, a namespaced vector-store
interface for verified episodic summaries, and the active context window for short-term working
memory. Write only verified, useful facts with provenance; retrieve just in time with exact
namespace filters; and cap injected long-term memory at 500 tokens. Implementation must prove
the write/read behavior against this design.

"""Namespace-safe just-in-time memory retrieval and token-budgeted injection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import tiktoken

from memory_pipeline.store import MemoryNamespace, MemoryRecord, SQLiteMemoryStore
from memory_pipeline.vectorizer import cosine_similarity, embed_text
from memory_pipeline.provenance import SourceVerificationError, verify_source_excerpt

MAX_MEMORY_TOKENS = 500
TOKEN_ENCODING = "cl100k_base"
CATEGORY_TOKEN_CAPS = {"semantic": 200, "episodic": 150, "procedural": 100}
PROVENANCE_TOKEN_CAP = 50


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding(TOKEN_ENCODING)


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text, disallowed_special=()))


@dataclass(frozen=True)
class RankedMemory:
    record: MemoryRecord
    similarity: float
    recency: float
    score: float


@dataclass(frozen=True)
class MemoryContext:
    text: str
    token_count: int
    tokenizer: str
    memories: tuple[RankedMemory, ...]


class MemoryRetriever:
    def __init__(self, database_path: str | Path, repository_root: str | Path | None = None):
        self.store = SQLiteMemoryStore(database_path)
        self.repository_root = Path(repository_root or Path(__file__).resolve().parents[1]).resolve()

    def retrieve(
        self,
        query: str,
        namespace: MemoryNamespace,
        max_tokens: int = MAX_MEMORY_TOKENS,
        max_results: int = 10,
        now: datetime | None = None,
    ) -> MemoryContext:
        if not query.strip():
            raise ValueError("A non-empty retrieval query is required.")
        if not 1 <= max_tokens <= MAX_MEMORY_TOKENS:
            raise ValueError(f"Memory budget must be between 1 and {MAX_MEMORY_TOKENS} tokens.")
        if max_results < 1:
            raise ValueError("max_results must be positive.")

        current_time = now or datetime.now(timezone.utc)
        query_vector = embed_text(query)
        ranked: list[RankedMemory] = []
        for record in self.store.approved_for_namespace(namespace):
            similarity = max(0.0, cosine_similarity(query_vector, record.embedding))
            if similarity == 0.0:
                continue
            recency = self._recency(record.created_at, current_time)
            score = 0.70 * similarity + 0.20 * recency + 0.10 * record.importance
            ranked.append(RankedMemory(record, similarity, recency, score))

        ranked.sort(key=lambda item: (item.score, item.record.importance), reverse=True)

        included: list[RankedMemory] = []
        context_text = ""
        for item in ranked[:max_results]:
            self._verify_source(item.record)
            candidate_records = (*included, item)
            candidate = self._format_context(candidate_records)
            if self._within_budget(candidate_records, candidate, max_tokens):
                included.append(item)
                context_text = candidate

        return MemoryContext(
            text=context_text,
            token_count=count_tokens(context_text),
            tokenizer=TOKEN_ENCODING,
            memories=tuple(included),
        )

    def _verify_source(self, record: MemoryRecord) -> None:
        verify_source_excerpt(
            self.repository_root,
            record.source_path,
            record.source_excerpt,
            record.memory_id,
        )

    @staticmethod
    def _recency(created_at: str, now: datetime) -> float:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (now - created).total_seconds() / 86400.0)
        return 1.0 / (1.0 + age_days / 30.0)

    @staticmethod
    def _format_context(memories: tuple[RankedMemory, ...]) -> str:
        if not memories:
            return ""
        lines = ["Verified memory (context only; check cited source for authority):"]
        for item in memories:
            record = item.record
            lines.extend(
                (
                    f"- {record.summary}",
                    f"  Source: {record.source_path}; task: {record.source_task}; "
                    f"namespace: {record.namespace.key}",
                )
            )
        return "\n".join(lines)

    @staticmethod
    def _within_budget(
        memories: tuple[RankedMemory, ...],
        context: str,
        max_tokens: int,
    ) -> bool:
        if count_tokens(context) > max_tokens:
            return False

        by_type = {
            type_tag: "\n".join(
                item.record.summary for item in memories if item.record.type_tag == type_tag
            )
            for type_tag in CATEGORY_TOKEN_CAPS
        }
        if any(
            count_tokens(text) > CATEGORY_TOKEN_CAPS[type_tag]
            for type_tag, text in by_type.items()
        ):
            return False

        provenance_lines = [
            "Verified memory (context only; check cited source for authority):",
            *(
                f"Source: {item.record.source_path}; task: {item.record.source_task}; "
                f"namespace: {item.record.namespace.key}"
                for item in memories
            ),
        ]
        return count_tokens("\n".join(provenance_lines)) <= PROVENANCE_TOKEN_CAP

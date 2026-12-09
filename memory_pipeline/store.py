"""SQLite persistence for source-linked, namespaced memory records."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Sequence


@dataclass(frozen=True)
class MemoryNamespace:
    repo: str
    branch: str
    env: str

    def __post_init__(self) -> None:
        if not all(isinstance(value, str) for value in (self.repo, self.branch, self.env)):
            raise ValueError("Repository, branch, and environment namespace values must be text.")
        repo = self.repo.strip().casefold()
        branch = self.branch.strip()
        env = self.env.strip().casefold()
        if not all((repo, branch, env)):
            raise ValueError("Repository, branch, and environment namespace values are required.")
        if any(":" in value for value in (repo, branch, env)):
            raise ValueError("Namespace values cannot contain ':' separators.")
        object.__setattr__(self, "repo", repo)
        object.__setattr__(self, "branch", branch)
        object.__setattr__(self, "env", env)

    @property
    def key(self) -> str:
        return f"{self.repo}:{self.branch}:{self.env}"


@dataclass(frozen=True)
class MemoryRecord:
    memory_id: str
    summary: str
    content: str
    namespace: MemoryNamespace
    type_tag: str
    feature_id: str
    source_task: str
    source_path: str
    source_excerpt: str
    source_commit: str
    created_at: str
    status: str
    importance: float
    sensitivity: str
    embedding: Sequence[float]


class SQLiteMemoryStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        if self.database_path != Path(":memory:"):
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(str(self.database_path), timeout=5.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 5000")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        schema_path = Path(__file__).with_name("schema.sql")
        schema = schema_path.read_text(encoding="utf-8")
        with self._connection() as connection:
            connection.executescript(schema)
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(memories)")
            }
            if "source_excerpt" not in columns:
                connection.execute(
                    "ALTER TABLE memories ADD COLUMN source_excerpt TEXT NOT NULL DEFAULT ''"
                )

    def put(self, record: MemoryRecord) -> None:
        values = (
            record.memory_id,
            record.summary,
            record.content,
            record.namespace.repo,
            record.namespace.branch,
            record.namespace.env,
            record.type_tag,
            record.feature_id,
            record.source_task,
            record.source_path,
            record.source_excerpt,
            record.source_commit,
            record.created_at,
            record.status,
            record.importance,
            record.sensitivity,
            json.dumps(list(record.embedding), separators=(",", ":")),
        )
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO memories (
                    memory_id, summary, content, namespace_repo, namespace_branch,
                    namespace_env, type_tag, feature_id, source_task, source_path,
                    source_excerpt, source_commit, created_at, status, importance, sensitivity,
                    embedding_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(memory_id) DO UPDATE SET
                    summary = excluded.summary,
                    content = excluded.content,
                    namespace_repo = excluded.namespace_repo,
                    namespace_branch = excluded.namespace_branch,
                    namespace_env = excluded.namespace_env,
                    type_tag = excluded.type_tag,
                    feature_id = excluded.feature_id,
                    source_task = excluded.source_task,
                    source_path = excluded.source_path,
                    source_excerpt = excluded.source_excerpt,
                    source_commit = excluded.source_commit,
                    created_at = excluded.created_at,
                    status = excluded.status,
                    importance = excluded.importance,
                    sensitivity = excluded.sensitivity,
                    embedding_json = excluded.embedding_json
                """,
                values,
            )

    def approved_for_namespace(self, namespace: MemoryNamespace) -> list[MemoryRecord]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM memories
                WHERE namespace_repo = ?
                  AND namespace_branch = ?
                  AND namespace_env = ?
                  AND status = 'approved'
                ORDER BY created_at DESC
                """,
                (namespace.repo, namespace.branch, namespace.env),
            ).fetchall()
        return [self._record_from_row(row) for row in rows]

    def get(self, memory_id: str) -> MemoryRecord | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM memories WHERE memory_id = ?",
                (memory_id,),
            ).fetchone()
        return self._record_from_row(row) if row is not None else None

    @staticmethod
    def _record_from_row(row: sqlite3.Row) -> MemoryRecord:
        try:
            embedding = json.loads(row["embedding_json"])
        except (json.JSONDecodeError, TypeError) as error:
            raise ValueError(f"Stored vector for memory {row['memory_id']} is invalid.") from error
        if not isinstance(embedding, list) or not all(
            isinstance(value, (int, float)) for value in embedding
        ):
            raise ValueError(f"Stored vector for memory {row['memory_id']} is invalid.")

        return MemoryRecord(
            memory_id=row["memory_id"],
            summary=row["summary"],
            content=row["content"],
            namespace=MemoryNamespace(
                repo=row["namespace_repo"],
                branch=row["namespace_branch"],
                env=row["namespace_env"],
            ),
            type_tag=row["type_tag"],
            feature_id=row["feature_id"],
            source_task=row["source_task"],
            source_path=row["source_path"],
            source_excerpt=row["source_excerpt"],
            source_commit=row["source_commit"],
            created_at=row["created_at"],
            status=row["status"],
            importance=float(row["importance"]),
            sensitivity=row["sensitivity"],
            embedding=embedding,
        )

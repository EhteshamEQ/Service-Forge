CREATE TABLE IF NOT EXISTS memories (
    memory_id TEXT PRIMARY KEY,
    summary TEXT NOT NULL CHECK (length(trim(summary)) > 0),
    content TEXT NOT NULL CHECK (length(trim(content)) > 0),
    namespace_repo TEXT NOT NULL,
    namespace_branch TEXT NOT NULL,
    namespace_env TEXT NOT NULL,
    type_tag TEXT NOT NULL CHECK (type_tag IN ('semantic', 'episodic', 'procedural')),
    feature_id TEXT NOT NULL,
    source_task TEXT NOT NULL,
    source_path TEXT NOT NULL,
    source_excerpt TEXT NOT NULL,
    source_commit TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('approved', 'superseded')),
    importance REAL NOT NULL CHECK (importance >= 0.0 AND importance <= 1.0),
    sensitivity TEXT NOT NULL CHECK (sensitivity IN ('public', 'internal')),
    embedding_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_scope_status
    ON memories (namespace_repo, namespace_branch, namespace_env, status);

CREATE INDEX IF NOT EXISTS idx_memories_scope_feature_type
    ON memories (namespace_repo, namespace_branch, namespace_env, feature_id, type_tag);

CREATE INDEX IF NOT EXISTS idx_memories_created_at
    ON memories (created_at);

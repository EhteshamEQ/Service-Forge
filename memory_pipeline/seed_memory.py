"""Seed the local store with the verified Feature 1 travel-buffer decision."""

from __future__ import annotations

import argparse
from pathlib import Path

from memory_pipeline.store import MemoryNamespace, SQLiteMemoryStore
from memory_pipeline.write_path import AsyncMemoryWriter, feature1_travel_buffer_event

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = Path(__file__).with_name("memory_store.sqlite3")


def current_branch() -> str:
    import subprocess

    result = subprocess.run(
        ["git", "-C", str(REPOSITORY_ROOT), "branch", "--show-current"],
        check=True,
        capture_output=True,
        text=True,
    )
    branch = result.stdout.strip()
    if not branch:
        raise RuntimeError("Cannot determine the current Git branch; pass --branch explicitly.")
    return branch


def seed(database_path: Path, namespace: MemoryNamespace) -> None:
    SQLiteMemoryStore(database_path)
    with AsyncMemoryWriter(database_path) as writer:
        future = writer.enqueue(feature1_travel_buffer_event(namespace))
        writer.flush()
        future.result()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--repo", default="service-forge")
    parser.add_argument("--branch", default=None)
    parser.add_argument("--env", default="dev")
    args = parser.parse_args()
    namespace = MemoryNamespace(args.repo, args.branch or current_branch(), args.env)
    seed(args.db, namespace)
    print(f"Seeded Feature 1 travel-buffer decision into {args.db} ({namespace.key}).")


if __name__ == "__main__":
    main()

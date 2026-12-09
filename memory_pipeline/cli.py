"""Command-line entry points for initializing and demonstrating agent memory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from memory_pipeline.demo_round_trip import run_demo
from memory_pipeline.read_path import MemoryRetriever
from memory_pipeline.seed_memory import DEFAULT_DATABASE, current_branch, seed
from memory_pipeline.store import MemoryNamespace, SQLiteMemoryStore
from memory_pipeline.write_path import AsyncMemoryWriter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DATABASE)
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Create the SQLite schema.")
    seed_parser = subparsers.add_parser("seed", help="Store the Feature 1 travel-buffer fact.")
    write_parser = subparsers.add_parser("write", help="Write an approved, source-linked memory.")
    retrieve_parser = subparsers.add_parser("retrieve", help="Retrieve bounded memory context.")
    demo_parser = subparsers.add_parser("demo", help="Run the later-call round-trip demonstration.")

    for command_parser in (seed_parser, write_parser, retrieve_parser, demo_parser):
        command_parser.add_argument("--repo", default="service-forge")
        command_parser.add_argument("--branch", default=None)
        command_parser.add_argument("--env", default="dev")
    write_parser.add_argument(
        "--type",
        dest="type_tag",
        choices=("semantic", "episodic", "procedural"),
        required=True,
    )
    write_parser.add_argument("--summary", required=True)
    write_parser.add_argument("--content", required=True)
    write_parser.add_argument("--feature-id", required=True)
    write_parser.add_argument("--source-task", required=True)
    write_parser.add_argument("--source-path", required=True)
    write_parser.add_argument("--source-excerpt", required=True)
    write_parser.add_argument(
        "--source-kind",
        choices=("decision_record", "verified_task_summary", "bugfix_summary"),
        required=True,
    )
    write_parser.add_argument("--source-commit", default="")
    write_parser.add_argument("--importance", type=float, default=0.7)
    write_parser.add_argument("--verified", action="store_true")
    write_parser.add_argument("--approved", action="store_true")
    write_parser.add_argument("--human-approved", action="store_true")
    retrieve_parser.add_argument("--query", required=True)

    args = parser.parse_args()
    if args.command == "init":
        SQLiteMemoryStore(args.db)
        print(f"Initialized {args.db}.")
        return

    namespace = MemoryNamespace(args.repo, args.branch or current_branch(), args.env)
    if args.command == "seed":
        seed(args.db, namespace)
        print(f"Seeded the verified Feature 1 decision ({namespace.key}).")
    elif args.command == "write":
        event = {
            "summary": args.summary,
            "content": args.content,
            "namespace": {
                "repo": namespace.repo,
                "branch": namespace.branch,
                "env": namespace.env,
            },
            "type_tag": args.type_tag,
            "feature_id": args.feature_id,
            "source_task": args.source_task,
            "source_path": args.source_path,
            "source_excerpt": args.source_excerpt,
            "source_commit": args.source_commit,
            "importance": args.importance,
            "verified": args.verified,
            "approved": args.approved,
            "human_approved": args.human_approved,
            "source_kind": args.source_kind,
        }
        with AsyncMemoryWriter(args.db) as writer:
            future = writer.enqueue(event)
            writer.flush()
            future.result()
        print("Memory write completed and verified.")
    elif args.command == "retrieve":
        context = MemoryRetriever(args.db).retrieve(args.query, namespace)
        print(
            json.dumps(
                {
                    "namespace": namespace.key,
                    "tokenizer": context.tokenizer,
                    "token_count": context.token_count,
                    "context": context.text,
                },
                indent=2,
            )
        )
    elif args.command == "demo":
        print(json.dumps(run_demo(args.db, namespace), indent=2))


if __name__ == "__main__":
    main()

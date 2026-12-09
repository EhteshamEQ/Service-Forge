"""Deterministic change list between two review rounds (stdlib only).

`snapshot` records the SHA-256 of every in-scope file when a review report is saved. `diff` compares the working tree with an
earlier snapshot and prints the files added, changed and removed, so a re-review can be told exactly what to re-read instead of
re-reading the whole feature. The review agent has no shell: the Coordinator runs this and pastes the output into the prompt.

Scope is every tracked and untracked, non-ignored file except the review reports and manifests themselves (`docs/reviews/`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXCLUDED_PREFIXES = ("docs/reviews/",)
SCHEMA = 1


def list_scope(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root, capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {result.stderr.strip()}")
    return sorted({name for name in result.stdout.splitlines() if name and not name.startswith(EXCLUDED_PREFIXES)})


def hash_files(root: Path, paths: list[str]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in paths:
        target = root / path
        if target.is_file():
            hashes[path] = hashlib.sha256(target.read_bytes()).hexdigest()
    return hashes


def diff_manifests(previous: dict[str, str], current: dict[str, str]) -> dict[str, list[str]]:
    return {
        "added": sorted(set(current) - set(previous)),
        "changed": sorted(path for path in set(current) & set(previous) if current[path] != previous[path]),
        "removed": sorted(set(previous) - set(current)),
    }


def load_manifest(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA or not isinstance(data.get("files"), dict):
        raise ValueError(f"{path} is not a review manifest (schema {SCHEMA})")
    return data["files"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot = commands.add_parser("snapshot", help="write a manifest of file hashes")
    snapshot.add_argument("--out", required=True, help="manifest path, for example docs/reviews/run5-manifest.json")
    diff = commands.add_parser("diff", help="list files added, changed and removed since a manifest")
    diff.add_argument("previous", help="manifest written by an earlier snapshot")
    diff.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args(argv)

    current = hash_files(ROOT, list_scope(ROOT))
    if args.command == "snapshot":
        target = ROOT / args.out
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"schema": SCHEMA, "files": current}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"review manifest written: {len(current)} files -> {args.out}")
        return 0

    changes = diff_manifests(load_manifest(ROOT / args.previous), current)
    if args.json:
        print(json.dumps(changes, indent=2))
    else:
        for label in ("changed", "added", "removed"):
            print(f"{label} ({len(changes[label])}):")
            for path in changes[label]:
                print(f"  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Save a review-agent's final report verbatim from its Claude Code subagent transcript (stdlib only).

The review agent is read-only, so it cannot write its own report. Re-typing a 25k-character report by hand is slow and risks
silent edits. This script copies the text of the agent's final `SubagentHandback` call from
`~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl` into the destination file, byte for byte, behind a short
provenance note. It depends on the transcript format of the current Claude Code release; if the format changes it refuses to
guess and says so, and the report can still be saved by hand.

    python pipeline/shared/save_review_report.py <agent-id> --dest docs/reviews/feature-2-parts-reservation-review-run6.md --note "Run 6, delta re-review"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = Path.home() / ".claude" / "projects"
HANDBACK_TOOLS = {"SubagentHandback"}


def find_transcript(agent_id: str, projects: Path = PROJECTS) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9]{6,64}", agent_id):
        raise ValueError(f"'{agent_id}' is not an agent id")
    matches = sorted(projects.glob(f"*/*/subagents/agent-{agent_id}.jsonl"), key=lambda p: p.stat().st_mtime)
    if not matches:
        raise FileNotFoundError(f"no transcript for agent {agent_id} under {projects}")
    return matches[-1]


def extract_report(transcript: Path) -> str:
    report = None
    # split on "\n" only: str.splitlines() also breaks on U+2028, U+0085 and others that can appear inside a JSON string
    for line in transcript.read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        content = (json.loads(line).get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if block.get("type") == "tool_use" and block.get("name") in HANDBACK_TOOLS:
                message = (block.get("input") or {}).get("message")
                if isinstance(message, str) and message.strip():
                    report = message
    if report is None:
        raise ValueError(f"{transcript.name} has no SubagentHandback message; save the report by hand")
    return report


def build_document(report: str, note: str, agent_id: str) -> str:
    digest = hashlib.sha256(report.encode("utf-8")).hexdigest()[:16]
    header = f"> {note.strip()} Saved verbatim by `pipeline/shared/save_review_report.py` from agent {agent_id} (report SHA-256 {digest}); nothing below the line was edited.\n\n---\n\n"
    return header + report.rstrip("\n") + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("agent_id", help="id of the review agent run (shown when it was launched)")
    parser.add_argument("--dest", required=True, help="report path, normally docs/reviews/<feature-id>-review*.md")
    parser.add_argument("--note", required=True, help="one-line description of this run for the provenance header")
    parser.add_argument("--force", action="store_true", help="overwrite an existing destination")
    args = parser.parse_args(argv)

    dest = (ROOT / args.dest).resolve()
    if ROOT.resolve() not in dest.parents or "docs" not in dest.relative_to(ROOT).parts[:1]:
        print("destination must be under docs/", file=sys.stderr)
        return 2
    if dest.exists() and not args.force:
        print(f"{args.dest} already exists; pass --force to overwrite", file=sys.stderr)
        return 2
    report = extract_report(find_transcript(args.agent_id))
    if "STATUS:" not in report.splitlines()[-1] and "STATUS:" not in report[-200:]:
        print("warning: the report does not end with a STATUS line", file=sys.stderr)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(build_document(report, args.note, args.agent_id), encoding="utf-8")
    print(f"saved {len(report)} characters to {args.dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""PreToolUse hook (matcher Edit|Write): block a write whose proposed content contains a secret.

Reads the harness JSON on stdin. Exit 2 blocks the tool call and shows stderr to the model; exit 0 allows it. The matched
value is never printed or logged: only rule id, file and line. Any internal error exits 1 (a visible, non-blocking error).
It sees Edit and Write only, so a write made through Bash is not covered; the commit-time and CI scan is the authoritative gate.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT / "pipeline" / "shared"))

from secrets_scan import scan_text  # noqa: E402

AUDIT = Path(os.environ.get("SECRETS_GUARD_AUDIT") or Path(__file__).resolve().parent / "secrets-audit.jsonl")


def proposed_text(tool_input: dict) -> str:
    parts = [tool_input.get("content"), tool_input.get("new_string")]
    parts += [edit.get("new_string") for edit in tool_input.get("edits", []) if isinstance(edit, dict)]
    return "\n".join(part for part in parts if isinstance(part, str))


def audit(tool: str, path: str, verdict: str, rules: list[str], payload: dict | None = None) -> None:
    record = {"ts": int(time.time()), "tool": tool, "file": path, "verdict": verdict, "rules": rules}
    if payload is not None:
        record["payloadKeys"] = sorted(payload)
        record["agent"] = payload.get("agent_type") or payload.get("agent_id")
    try:
        with AUDIT.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
    except OSError:
        pass


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        tool_input = payload.get("tool_input") or {}
        path = str(tool_input.get("file_path", "<unknown>"))
        findings, _ = scan_text(proposed_text(tool_input), path)
    except Exception as error:  # noqa: BLE001 - report any failure, never swallow it silently
        print(f"secrets_guard: internal error ({type(error).__name__}); write not checked", file=sys.stderr)
        return 1
    tool = str(payload.get("tool_name", "?"))
    if not findings:
        audit(tool, path, "clean", [], payload)
        return 0
    rules = sorted({finding.rule for finding in findings})
    audit(tool, path, "blocked", rules, payload)
    lines = ", ".join(f"{finding.rule} at line {finding.line}" for finding in findings)
    print(
        f"BLOCKED by secrets_guard: {lines} in {path} (value not shown). Remove the secret and read it from an "
        "environment variable instead; do not retry the same content.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

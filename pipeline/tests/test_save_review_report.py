"""Tests for saving a review report verbatim from a subagent transcript (synthetic transcripts only)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "shared"))

import save_review_report as srr  # noqa: E402

REPORT = "# Review: feature-x\n\n| ID | Verdict |\n|---|---|\n| AC-01 | Pass |\n\nUnicode ≥ 1 and <b>markup</b> stay as they are.\n\nSTATUS: DONE"


def row(content: list[dict]) -> str:
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": content}})


class SaveReviewReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.projects = Path(self.tmp.name)
        self.dir = self.projects / "proj" / "session" / "subagents"
        self.dir.mkdir(parents=True)

    def transcript(self, agent_id: str, lines: list[str]) -> Path:
        path = self.dir / f"agent-{agent_id}.jsonl"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_the_handback_message_is_extracted_exactly(self) -> None:
        path = self.transcript(
            "abc123def",
            [
                row([{"type": "text", "text": "working"}]),
                row([{"type": "tool_use", "name": "Read", "input": {"file_path": "x"}}]),
                row([{"type": "tool_use", "name": "SubagentHandback", "input": {"message": REPORT}}]),
                row([{"type": "text", "text": "The report is delivered."}]),
            ],
        )
        self.assertEqual(REPORT, srr.extract_report(path))

    def test_unicode_line_separators_inside_the_report_do_not_break_extraction(self) -> None:
        tricky = REPORT + "  separator \u0085 next-line \x0c form-feed\nSTATUS: DONE"
        path = self.transcript(
            "abc123def", [row([{"type": "tool_use", "name": "SubagentHandback", "input": {"message": tricky}}])]
        )
        self.assertEqual(tricky, srr.extract_report(path))

    def test_the_last_handback_wins(self) -> None:
        path = self.transcript(
            "abc123def",
            [
                row([{"type": "tool_use", "name": "SubagentHandback", "input": {"message": "draft"}}]),
                row([{"type": "tool_use", "name": "SubagentHandback", "input": {"message": REPORT}}]),
            ],
        )
        self.assertEqual(REPORT, srr.extract_report(path))

    def test_a_transcript_without_a_handback_is_refused_not_guessed(self) -> None:
        path = self.transcript("abc123def", [row([{"type": "text", "text": "only prose"}])])
        with self.assertRaisesRegex(ValueError, "no SubagentHandback"):
            srr.extract_report(path)

    def test_the_transcript_is_found_by_agent_id_and_bad_ids_are_rejected(self) -> None:
        self.transcript("abc123def", [row([])])
        self.assertEqual("agent-abc123def.jsonl", srr.find_transcript("abc123def", self.projects).name)
        with self.assertRaises(FileNotFoundError):
            srr.find_transcript("zzz999zzz", self.projects)
        for bad in ("../x", "a b", "short"):
            with self.assertRaises(ValueError):
                srr.find_transcript(bad, self.projects)

    def test_the_document_keeps_the_report_unchanged_behind_a_provenance_header(self) -> None:
        document = srr.build_document(REPORT, "Run 9, delta re-review.", "abc123def")
        self.assertTrue(document.startswith("> Run 9, delta re-review. Saved verbatim"))
        body = document.split("\n---\n\n", 1)[1]
        self.assertEqual(REPORT + "\n", body)


if __name__ == "__main__":
    unittest.main()

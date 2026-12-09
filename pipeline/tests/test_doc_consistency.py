"""Tests for the documentation consistency checks: each check must pass on good input and fail on a specific broken input."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "shared"))

import doc_consistency as dc  # noqa: E402

WORKSPACE = ROOT / dc.WORKSPACE


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class RealRepositoryTests(unittest.TestCase):
    def test_the_repository_is_consistent(self) -> None:
        findings, checks = dc.run_all(ROOT)
        self.assertEqual([], [f"{f.check} {f.where}: {f.message}" for f in findings])
        self.assertEqual(["counts", "line-refs", "stage-list", "acceptances"], checks)


class CountsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.validation = read(WORKSPACE / "validation-results.md")
        self.risk = read(WORKSPACE / "risk-assessment-report.md")

    def test_a_wrong_number_in_the_risk_report_is_found(self) -> None:
        broken = self.risk.replace("backend 115", "backend 103", 1)
        findings = dc.check_counts(self.validation, broken)
        self.assertTrue(any("G9 backend is 103" in f.message for f in findings), findings)

    def test_a_table_that_disagrees_with_the_verbatim_output_is_found(self) -> None:
        broken = self.validation.replace("**98** (+3 `JobLockTableTests`)", "**99** (+3 `JobLockTableTests`)", 1)
        findings = dc.check_counts(broken, self.risk)
        self.assertTrue(any("mcp: table says 99" in f.message for f in findings), findings)

    def test_a_missing_verbatim_block_is_found(self) -> None:
        broken = self.validation.replace("### Pipeline state and memory suites", "### Renamed", 1)
        self.assertTrue(any("no verbatim state output" in f.message for f in dc.check_counts(broken, self.risk)))


class SourceCountTests(unittest.TestCase):
    ROWS = (
        "| MCP server (`unittest discover`) | 1 | 2 | **{mcp}** | 0 |\n"
        "| Pipeline state and memory (`x`) | 1 | 1 | **0** | 0 |\n"
        "| Registry consistency and secrets scan (`x`) | n/a | n/a | **0** | 0 |\n"
        "| Review tooling (`x`) | n/a | n/a | **0** | 0 |\n"
    )

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        tests = self.root / "tools" / "serviceforge_dispatch_mcp" / "tests"
        tests.mkdir(parents=True)
        (tests / "test_sample.py").write_text(
            "class T:\n    def test_one(self):\n        pass\n    async def test_two(self):\n        pass\n"
            "    def helper(self):\n        pass\n\ndef test_module_level():\n    pass\n",
            encoding="utf-8",
        )
        for _, _, patterns in dc.SOURCE_COUNTS[1:]:
            for pattern in patterns:
                target = self.root / pattern
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("", encoding="utf-8")

    def test_sync_async_and_module_level_tests_are_all_counted_and_helpers_are_not(self) -> None:
        self.assertEqual(3, dc.count_tests(self.root, ["tools/serviceforge_dispatch_mcp/tests/test_*.py"]))

    def test_a_table_that_matches_the_sources_passes(self) -> None:
        self.assertEqual([], dc.check_source_counts(self.ROWS.format(mcp=3), self.root))

    def test_a_test_added_after_the_recorded_run_is_found(self) -> None:
        findings = dc.check_source_counts(self.ROWS.format(mcp=2), self.root)
        self.assertEqual(1, len(findings))
        self.assertIn("table says 2, the sources have 3", findings[0].message)

    def test_a_missing_row_is_found(self) -> None:
        rows = self.ROWS.replace("| Review tooling", "| Renamed")
        self.assertTrue(any("no 'review tooling' row" in f.message for f in dc.check_source_counts(rows.format(mcp=3), self.root)))

    def test_the_real_repository_table_matches_the_sources(self) -> None:
        findings, checks = dc.run_all(ROOT, strict_counts=True)
        self.assertEqual([], [f"{f.check} {f.where}: {f.message}" for f in findings])
        self.assertIn("source-counts", checks)


class LineRefTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "Widget.java").write_text("line1\nclass Widget {\n  void spin() {}\n}\n", encoding="utf-8")
        self.index = {"Widget.java": ["Widget.java"]}

    def table(self, element: str, kind: str, evidence: str) -> str:
        return f"| Element | Kind | Traced to | Evidence |\n|---|---|---|---|\n| {element} | {kind} | ADR 1 | {evidence} |\n"

    def test_a_correct_reference_passes(self) -> None:
        self.assertEqual([], dc.check_line_refs(self.table("`Widget`", "class", "Widget.java:2-4"), self.root, self.index))

    def test_a_range_past_the_end_of_the_file_is_found(self) -> None:
        findings = dc.check_line_refs(self.table("`Widget`", "class", "Widget.java:2-40"), self.root, self.index)
        self.assertTrue(any("past the end" in f.message for f in findings), findings)

    def test_an_unknown_file_is_found(self) -> None:
        findings = dc.check_line_refs(self.table("`Widget`", "class", "Gadget.java:1"), self.root, self.index)
        self.assertTrue(any("not a file" in f.message for f in findings), findings)

    def test_a_symbol_that_moved_away_from_the_cited_lines_is_found(self) -> None:
        (self.root / "Widget.java").write_text("a\n" * 30 + "class Widget {}\n", encoding="utf-8")
        findings = dc.check_line_refs(self.table("`Widget`", "class", "Widget.java:2-4"), self.root, self.index)
        self.assertTrue(any("'Widget' is not within" in f.message for f in findings), findings)

    def test_a_second_range_after_a_comma_is_checked_too(self) -> None:
        (self.root / "Widget.java").write_text("a\n" * 30 + "class Widget {}\n", encoding="utf-8")
        self.assertEqual([], dc.check_line_refs(self.table("`Widget`", "class", "Widget.java:2, 31"), self.root, self.index))

    def test_rows_that_do_not_name_a_definition_are_not_symbol_checked(self) -> None:
        self.assertEqual([], dc.check_line_refs(self.table("`GET /api/x`", "endpoint", "Widget.java:2"), self.root, self.index))


class StageListTests(unittest.TestCase):
    STAGES = ["requirements", "architecture-review", "planning"]

    def test_matching_list_passes(self) -> None:
        text = "stages registered in `pipeline/stages.json` (requirements, architecture review, planning), in order"
        self.assertEqual([], dc.check_stage_list(text, self.STAGES))

    def test_a_missing_stage_is_found(self) -> None:
        text = "stages registered in `pipeline/stages.json` (requirements, architecture review), in order"
        self.assertEqual(1, len(dc.check_stage_list(text, self.STAGES)))

    def test_the_real_agents_file_lists_every_registered_stage(self) -> None:
        stages = [s["id"] for s in json.loads(read(ROOT / "pipeline" / "stages.json"))["stages"]]
        self.assertEqual([], dc.check_stage_list(read(ROOT / "AGENTS.md"), stages))


class AcceptanceTests(unittest.TestCase):
    RISK = "| T-8 | something | 2 | 2 | 4 | **Accepted by the human on 2026-12-09 for mock** | Low |\n"
    DECISIONS = "- **Accepted by the human on 2026-12-09 (register):** T-8 unbounded list\n"

    def test_matching_acceptance_passes(self) -> None:
        self.assertEqual([], dc.check_acceptances(self.RISK, self.DECISIONS))

    def test_an_acceptance_missing_from_the_decisions_log_is_found(self) -> None:
        findings = dc.check_acceptances(self.RISK, "- nothing here\n")
        self.assertTrue(any("not in the decisions log" in f.message for f in findings))

    def test_a_date_mismatch_is_found(self) -> None:
        findings = dc.check_acceptances(self.RISK, self.DECISIONS.replace("12-09", "12-10"))
        self.assertTrue(any("dated 2026-12-10" in f.message for f in findings))

    def test_a_one_sided_acceptance_in_the_decisions_log_is_found(self) -> None:
        findings = dc.check_acceptances("| T-8 | something | no acceptance here |\n", self.DECISIONS)
        self.assertTrue(any("risk register row has no acceptance" in f.message for f in findings))


if __name__ == "__main__":
    unittest.main()

"""Tests for the review change list: pure functions on a temporary directory, no real repository state."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "shared"))

import review_delta  # noqa: E402


class ReviewDeltaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name, text in {"a.txt": "one", "b.txt": "two", "sub/c.txt": "three"}.items():
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

    def snapshot(self) -> dict[str, str]:
        return review_delta.hash_files(self.root, ["a.txt", "b.txt", "sub/c.txt", "new.txt", "gone.txt"])

    def test_no_change_means_an_empty_delta(self) -> None:
        before = self.snapshot()
        self.assertEqual({"added": [], "changed": [], "removed": []}, review_delta.diff_manifests(before, self.snapshot()))

    def test_added_changed_and_removed_files_are_reported_exactly(self) -> None:
        before = self.snapshot()
        (self.root / "b.txt").write_text("two edited", encoding="utf-8")
        (self.root / "new.txt").write_text("fresh", encoding="utf-8")
        (self.root / "sub" / "c.txt").unlink()
        delta = review_delta.diff_manifests(before, self.snapshot())
        self.assertEqual(["b.txt"], delta["changed"])
        self.assertEqual(["new.txt"], delta["added"])
        self.assertEqual(["sub/c.txt"], delta["removed"])

    def test_a_one_byte_edit_is_detected_and_a_rewrite_with_the_same_text_is_not(self) -> None:
        before = self.snapshot()
        (self.root / "a.txt").write_text("one", encoding="utf-8")
        self.assertEqual([], review_delta.diff_manifests(before, self.snapshot())["changed"])
        (self.root / "a.txt").write_text("onE", encoding="utf-8")
        self.assertEqual(["a.txt"], review_delta.diff_manifests(before, self.snapshot())["changed"])

    def test_manifest_round_trip_and_rejection_of_a_foreign_file(self) -> None:
        manifest = self.root / "m.json"
        manifest.write_text(json.dumps({"schema": review_delta.SCHEMA, "files": self.snapshot()}), encoding="utf-8")
        self.assertEqual(self.snapshot(), review_delta.load_manifest(manifest))
        manifest.write_text(json.dumps({"schema": 99, "files": {}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            review_delta.load_manifest(manifest)

    def test_review_reports_and_manifests_are_out_of_scope(self) -> None:
        self.assertIn("docs/reviews/", review_delta.EXCLUDED_PREFIXES)
        self.assertTrue("docs/reviews/run1-manifest.json".startswith(review_delta.EXCLUDED_PREFIXES))

    def test_the_real_repository_scope_lists_source_files_and_not_reports(self) -> None:
        scope = review_delta.list_scope(ROOT)
        self.assertIn("pipeline/shared/review_delta.py", scope)
        self.assertFalse([p for p in scope if p.startswith("docs/reviews/")])


if __name__ == "__main__":
    unittest.main()

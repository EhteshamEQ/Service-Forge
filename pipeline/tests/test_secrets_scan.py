"""Tests for the secrets scanner and the PreToolUse hook. Fake credentials are assembled from fragments so the repo scan stays clean."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "shared"))

import secrets_scan  # noqa: E402

HOOK = ROOT / ".claude" / "hooks" / "secrets_guard.py"
SETTINGS = ROOT / ".claude" / "settings.json"

FAKE_AWS = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
FAKE_GITHUB = "gh" + "p_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
FAKE_PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"
FAKE_PASSWORD_LINE = 'db_pass' + 'word = "' + "Zx9!kQ7rT2mW4vB8" + '"'


def run_hook(payload: dict, audit: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "SECRETS_GUARD_AUDIT": str(audit), "CLAUDE_PROJECT_DIR": str(ROOT)}
    return subprocess.run(
        [sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, env=env, check=False
    )


class ScannerRuleTests(unittest.TestCase):
    def rules(self, text: str) -> set[str]:
        return {finding.rule for finding in secrets_scan.scan_text(text)[0]}

    def test_each_high_confidence_rule_fires(self) -> None:
        self.assertEqual({"AWS-ACCESS-KEY"}, self.rules(f"key = {FAKE_AWS}"))
        self.assertEqual({"GITHUB-TOKEN"}, self.rules(FAKE_GITHUB))
        self.assertEqual({"PRIVATE-KEY"}, self.rules(FAKE_PRIVATE_KEY))
        self.assertEqual({"GENERIC-CREDENTIAL"}, self.rules(FAKE_PASSWORD_LINE))

    def test_findings_carry_the_line_number(self) -> None:
        findings, _ = secrets_scan.scan_text(f"first\nsecond\nkey={FAKE_AWS}\n", "x.py")
        self.assertEqual([("AWS-ACCESS-KEY", "x.py", 3)], [(f.rule, f.path, f.line) for f in findings])

    def test_benign_text_and_placeholders_pass(self) -> None:
        for text in (
            "reserve 3 units of part P-100 for job J-1",
            'password = "changeme-changeme"',
            'api_key = "${API_KEY_FROM_ENV}"',
            'secret = "aaaaaaaaaaaaaaaa"',
            "The word password appears here without a value",
        ):
            with self.subTest(text=text):
                self.assertEqual(set(), self.rules(text))

    def test_allow_marker_suppresses_only_the_named_rule_and_is_reported(self) -> None:
        line = f"x = {FAKE_AWS}  # secrets-scan: allow AWS-ACCESS-KEY test fixture"
        findings, allowed = secrets_scan.scan_text(line, "t.py")
        self.assertEqual([], findings)
        self.assertEqual([("AWS-ACCESS-KEY", "t.py", 1)], [(a.rule, a.path, a.line) for a in allowed])
        other = f"x = {FAKE_AWS}  # secrets-scan: allow JWT wrong rule"
        self.assertEqual({"AWS-ACCESS-KEY"}, self.rules(other))

    def test_the_scanner_and_hook_sources_do_not_flag_themselves(self) -> None:
        for path in (secrets_scan.__file__, str(HOOK), __file__):
            with self.subTest(path=path):
                self.assertEqual([], secrets_scan.scan_text(Path(path).read_text(encoding="utf-8"), path)[0])


class HookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.audit = Path(self.tmp.name) / "audit.jsonl"

    def test_write_with_a_secret_is_blocked_with_exit_2_and_the_value_is_never_echoed(self) -> None:
        payload = {"tool_name": "Write", "tool_input": {"file_path": "config.py", "content": f"KEY = '{FAKE_AWS}'\n"}}
        result = run_hook(payload, self.audit)
        self.assertEqual(2, result.returncode)
        self.assertIn("AWS-ACCESS-KEY at line 1", result.stderr)
        self.assertNotIn(FAKE_AWS, result.stderr + result.stdout)
        self.assertNotIn(FAKE_AWS, self.audit.read_text(encoding="utf-8"))
        self.assertEqual("blocked", json.loads(self.audit.read_text(encoding="utf-8"))["verdict"])

    def test_edit_new_string_is_scanned_and_old_string_is_not(self) -> None:
        blocked = {"tool_name": "Edit", "tool_input": {"file_path": "a.py", "old_string": "x", "new_string": FAKE_PRIVATE_KEY}}
        self.assertEqual(2, run_hook(blocked, self.audit).returncode)
        removal = {"tool_name": "Edit", "tool_input": {"file_path": "a.py", "old_string": FAKE_PRIVATE_KEY, "new_string": "x"}}
        self.assertEqual(0, run_hook(removal, self.audit).returncode)

    def test_clean_content_is_allowed(self) -> None:
        payload = {"tool_name": "Write", "tool_input": {"file_path": "notes.md", "content": "reserve a part\n"}}
        self.assertEqual(0, run_hook(payload, self.audit).returncode)

    def test_malformed_input_is_a_visible_non_blocking_error(self) -> None:
        env = {**os.environ, "SECRETS_GUARD_AUDIT": str(self.audit)}
        result = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True, env=env, check=False)
        self.assertEqual(1, result.returncode)
        self.assertIn("internal error", result.stderr)


class SettingsTests(unittest.TestCase):
    def test_settings_register_exactly_one_pretooluse_hook_for_edit_and_write(self) -> None:
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        entries = settings["hooks"]["PreToolUse"]
        self.assertEqual(1, len(entries))
        self.assertEqual("Edit|Write", entries[0]["matcher"])
        commands = [hook["command"] for hook in entries[0]["hooks"]]
        self.assertEqual(1, len(commands))
        self.assertIn(".claude/hooks/secrets_guard.py", commands[0])
        self.assertTrue(HOOK.is_file())
        self.assertEqual({"hooks"}, set(settings), "settings.json should only carry the hook")


if __name__ == "__main__":
    unittest.main()

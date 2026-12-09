"""Deterministic secrets scanner (stdlib only): the stand-in for gitleaks/trufflehog in this training repo.

Used three ways: the PreToolUse hook (`.claude/hooks/secrets_guard.py`), the git pre-commit hook and CI (`--staged`,
`--tracked`), and the review stage (`--tracked --report docs/reviews/secrets-scan-result.json`, read by checklist item SEC-01).
It prints rule id, file and line only. A matched value is never printed, logged or written to a report.

A line can opt out with `secrets-scan: allow <RULE-ID> <reason>`; every such marker is listed in the report so a reviewer can
confirm it (an allow-list is itself a bypass surface).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RULES: dict[str, re.Pattern[str]] = {
    "AWS-ACCESS-KEY": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "GITHUB-TOKEN": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "SLACK-TOKEN": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "PRIVATE-KEY": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "API-KEY-SK": re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b"),
    "GOOGLE-API-KEY": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "JWT": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
}

GENERIC_ASSIGNMENT = re.compile(
    r"(?i)[\w.-]*(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\w*"
    r"[\"']?\s*[:=]\s*[\"']([^\"'\s]{12,})[\"']"
)
GENERIC_RULE = "GENERIC-CREDENTIAL"
PLACEHOLDER = re.compile(r"(?i)example|changeme|placeholder|your[_-]|xxxx|<|\$\{|\{\{|dummy|sample|redacted|\*{4}")
ALLOW = re.compile(r"secrets-scan:\s*allow\s+([A-Z0-9-]+)")
SKIP_NAMES = {"package-lock.json", "secrets-scan-result.json"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".pptx", ".jar", ".class", ".sqlite3", ".pyc", ".woff", ".woff2"}
RULE_IDS = sorted([*RULES, GENERIC_RULE])


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    line: int


@dataclass(frozen=True)
class Allowed:
    rule: str
    path: str
    line: int


def _entropy(value: str) -> float:
    counts = {char: value.count(char) for char in set(value)}
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def scan_text(text: str, path: str = "<content>") -> tuple[list[Finding], list[Allowed]]:
    findings: list[Finding] = []
    allowed: list[Allowed] = []
    for number, line in enumerate(text.splitlines(), start=1):
        permitted = set(ALLOW.findall(line))
        hits: set[str] = {rule for rule, pattern in RULES.items() if pattern.search(line)}
        for match in GENERIC_ASSIGNMENT.finditer(line):
            value = match.group(1)
            if not PLACEHOLDER.search(value) and _entropy(value) >= 3.0:
                hits.add(GENERIC_RULE)
        for rule in sorted(hits):
            if rule in permitted:
                allowed.append(Allowed(rule, path, number))
            else:
                findings.append(Finding(rule, path, number))
    return findings, allowed


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def _read(path: str) -> str | None:
    target = ROOT / path
    if not target.is_file() or target.name in SKIP_NAMES or target.suffix.lower() in SKIP_SUFFIXES:
        return None
    data = target.read_bytes()
    if b"\x00" in data:
        return None
    return data.decode("utf-8", errors="ignore")


def files_for(mode: str, base: str | None) -> list[str]:
    if mode == "staged":
        names = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    elif mode == "diff":
        names = _git("diff", base or "HEAD", "--name-only", "--diff-filter=ACMR") + _git("ls-files", "--others", "--exclude-standard")
    else:
        names = _git("ls-files", "--cached", "--others", "--exclude-standard")
    return sorted({name for name in names.splitlines() if name})


def scan_files(paths: list[str]) -> tuple[list[Finding], list[Allowed], list[str], str]:
    findings: list[Finding] = []
    allowed: list[Allowed] = []
    scanned: list[str] = []
    digest = hashlib.sha256()
    for path in paths:
        text = _read(path)
        if text is None:
            continue
        scanned.append(path)
        digest.update(path.encode())
        digest.update(hashlib.sha256(text.encode()).digest())
        file_findings, file_allowed = scan_text(text, path)
        findings += file_findings
        allowed += file_allowed
    return findings, allowed, scanned, digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true", help="scan files staged for commit")
    group.add_argument("--tracked", action="store_true", help="scan every tracked and untracked, non-ignored file")
    group.add_argument("--diff", metavar="BASE", help="scan files changed since BASE plus untracked files")
    parser.add_argument("--report", metavar="PATH", help="write a JSON verdict (no secret values) to PATH")
    args = parser.parse_args(argv)

    mode = "staged" if args.staged else "diff" if args.diff else "tracked"
    findings, allowed, scanned, digest = scan_files(files_for(mode, args.diff))
    report = {
        "verdict": "clean" if not findings else "findings",
        "mode": mode if mode != "diff" else f"diff:{args.diff}",
        "head": _git("rev-parse", "--short", "HEAD").strip(),
        "rules": RULE_IDS,
        "filesScanned": len(scanned),
        "contentSha256": digest,
        "findings": [f.__dict__ for f in findings],
        "allowMarkers": [a.__dict__ for a in allowed],
    }
    if args.report:
        target = ROOT / args.report
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for finding in findings:
        print(f"{finding.path}:{finding.line}: {finding.rule} (value not shown)", file=sys.stderr)
    print(f"secrets-scan {report['mode']}: {report['verdict']}, {len(scanned)} files, {len(allowed)} allow markers")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())

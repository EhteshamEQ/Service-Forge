"""Deterministic documentation consistency checks (stdlib only), the counterpart of secrets_scan.py for the review stage.

A review agent that re-reads dozens of documents samples them, so each round finds a different slice of stale statements.
This script finds the mechanical ones once, every time, and writes `docs/reviews/doc-consistency-result.json`; the reviewer
verifies that file instead of re-checking by reading. Checks:

  counts      test counts agree between the risk report, the validation table and the verbatim suite output
  source-counts (only with --strict-counts, used at review time) the validation table equals the number of `def test_`
              methods in the sources, so tests added after the last recorded run are caught
  line-refs   every `File.ext:line` in the traceability table is inside the file, and the element's name is near the line
  stage-list  the stage list in AGENTS.md equals pipeline/stages.json
  acceptances every risk the register marks 'Accepted by the human on <date>' is recorded with the same date in the decisions log
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = "pipeline/feature-2-parts-reservation"
SYMBOL_WINDOW = 4
REF = re.compile(r"([A-Za-z0-9_.-]+\.(?:java|py|ts|md|json|properties|yml)):(\d+(?:-\d+)?(?:,\s*\d+(?:-\d+)?)*)")
DEFINITION_KINDS = {
    "class", "method", "methods", "function", "functions", "record", "interface", "constant", "constants",
    "field", "fields", "helper", "helpers", "exception", "mcp tool", "enum", "model", "type", "type alias", "type aliases",
}


@dataclass(frozen=True)
class Finding:
    check: str
    where: str
    message: str


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^### {re.escape(heading)}[^\n]*\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M)
    return match.group(1) if match else ""


def _bold_count(text: str, row_start: str) -> int | None:
    for line in text.splitlines():
        if line.startswith(row_start):
            found = re.findall(r"\*\*(\d+)\*\*", line)
            if found:
                return int(found[-1])
    return None


def check_counts(validation: str, risk: str) -> list[Finding]:
    findings: list[Finding] = []
    table = {
        "backend": _bold_count(validation, "| Backend"),
        "mcp": _bold_count(validation, "| MCP"),
        "state": _bold_count(validation, "| Pipeline state and memory"),
    }
    verbatim = {
        "backend": re.findall(r"^Tests run: (\d+), Failures: \d+, Errors: \d+, Skipped: \d+$", _section(validation, "Backend"), re.M),
        "mcp": re.findall(r"^Ran (\d+) tests", _section(validation, "MCP server suite"), re.M),
        "state": re.findall(r"^Ran (\d+) tests", _section(validation, "Pipeline state and memory suites"), re.M),
    }
    for key, value in table.items():
        if value is None:
            findings.append(Finding("counts", "validation-results.md", f"no current {key} count found in the result table"))
            continue
        lines = verbatim[key]
        if not lines:
            findings.append(Finding("counts", "validation-results.md", f"no verbatim {key} output found"))
        elif int(lines[-1]) != value:
            findings.append(Finding("counts", "validation-results.md", f"{key}: table says {value}, verbatim output says {lines[-1]}"))
    g9 = next((line for line in risk.splitlines() if line.startswith("| G9 ")), "")
    for key, pattern in (("mcp", r"MCP (\d+)"), ("backend", r"backend (\d+)"), ("state", r"(?:pipeline state \+ memory|state \+ memory) (\d+)")):
        found = re.search(pattern, g9)
        if not found:
            findings.append(Finding("counts", "risk-assessment-report.md", f"G9 row has no {key} count"))
        elif table[key] is not None and int(found.group(1)) != table[key]:
            findings.append(Finding("counts", "risk-assessment-report.md", f"G9 {key} is {found.group(1)}, validation table says {table[key]}"))
    for key, pattern in (("mcp", r"unittest discover[^\n]*?\((\d+)\)"), ("backend", r"clean test`\s*\((\d+)\)")):
        found = re.search(pattern, risk)
        if found and table[key] is not None and int(found.group(1)) != table[key]:
            findings.append(Finding("counts", "risk-assessment-report.md", f"evidence section {key} is {found.group(1)}, validation table says {table[key]}"))
    return findings


SOURCE_COUNTS = [
    ("| MCP", "MCP server", ["tools/serviceforge_dispatch_mcp/tests/test_*.py"]),
    ("| Pipeline state and memory", "pipeline state and memory", ["pipeline/tests/test_state.py", "memory_pipeline/tests/test_memory_pipeline.py"]),
    ("| Registry consistency and secrets scan", "registry and secrets", ["pipeline/tests/test_registry_consistency.py", "pipeline/tests/test_secrets_scan.py"]),
    ("| Review tooling", "review tooling", ["pipeline/tests/test_review_delta.py", "pipeline/tests/test_save_review_report.py", "pipeline/tests/test_doc_consistency.py"]),
]


def count_tests(root: Path, patterns: list[str]) -> int:
    total = 0
    for pattern in patterns:
        for file in sorted(root.glob(pattern)):
            total += len(re.findall(r"^\s*(?:async\s+)?def test_", file.read_text(encoding="utf-8"), re.M))
    return total


def check_source_counts(validation: str, root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for row_start, label, patterns in SOURCE_COUNTS:
        recorded = _bold_count(validation, row_start)
        counted = count_tests(root, patterns)
        if recorded is None:
            findings.append(Finding("source-counts", "validation-results.md", f"no '{label}' row with a current count; the sources have {counted} tests"))
        elif recorded != counted:
            findings.append(Finding("source-counts", "validation-results.md", f"{label}: table says {recorded}, the sources have {counted} test methods"))
    return findings


def _identifier(element: str) -> str | None:
    quoted = re.search(r"`([^`]+)`", element)
    if not quoted:
        return None
    token = quoted.group(1)
    token = re.split(r"[(\s{/,]", token, maxsplit=1)[0]
    token = token.split(".")[-1].strip("`")
    return token if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token) else None


def check_line_refs(traceability: str, root: Path, index: dict[str, list[str]]) -> list[Finding]:
    findings: list[Finding] = []
    cache: dict[str, list[str]] = {}

    def lines_of(path: str) -> list[str]:
        if path not in cache:
            cache[path] = (root / path).read_text(encoding="utf-8", errors="ignore").splitlines()
        return cache[path]

    for number, row in enumerate(traceability.splitlines(), start=1):
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if not row.startswith("|") or len(cells) < 4 or cells[0] in {"Element", "---"} or set(cells[0]) <= {"-"}:
            continue
        refs = REF.findall(cells[-1])
        if not refs:
            continue
        kind = cells[1].split(",")[0].strip().lower()
        symbol = _identifier(cells[0]) if kind in DEFINITION_KINDS else None
        symbol_seen = symbol is None
        for name, ranges in refs:
            candidates = index.get(name, [])
            if not candidates:
                findings.append(Finding("line-refs", f"traceability.md:{number}", f"{name} is not a file in the repository"))
                continue
            for span in (part.strip() for part in ranges.split(",")):
                start_text, _, end_text = span.partition("-")
                start = int(start_text)
                end = int(end_text) if end_text else start
                ok = [path for path in candidates if end <= len(lines_of(path))]
                if not ok:
                    findings.append(Finding("line-refs", f"traceability.md:{number}", f"{name}:{span} is past the end of the file"))
                    continue
                if symbol and not symbol_seen:
                    for path in ok:
                        window = lines_of(path)[max(0, start - 1 - SYMBOL_WINDOW): end + SYMBOL_WINDOW]
                        if any(symbol in line for line in window):
                            symbol_seen = True
                            break
        if not symbol_seen:
            findings.append(Finding("line-refs", f"traceability.md:{number}", f"'{symbol}' is not within {SYMBOL_WINDOW} lines of any cited range"))
    return findings


def check_stage_list(agents_md: str, stage_ids: list[str]) -> list[Finding]:
    match = re.search(r"stages registered in `pipeline/stages\.json` \(([^)]*)\)", agents_md)
    if not match:
        return [Finding("stage-list", "AGENTS.md", "no 'stages registered in `pipeline/stages.json` (...)' sentence found")]
    listed = [item.strip().replace(" ", "-") for item in match.group(1).split(",") if item.strip()]
    if listed != stage_ids:
        return [Finding("stage-list", "AGENTS.md", f"lists {listed}, stages.json has {stage_ids}")]
    return []


def check_acceptances(risk: str, decisions: str) -> list[Finding]:
    accepted: dict[str, str] = {}
    for line in risk.splitlines():
        row = re.match(r"\|\s*([A-Z]-\d+)\s*\|", line)
        date = re.search(r"Accepted by the human on (\d{4}-\d{2}-\d{2})", line)
        if row and date:
            accepted[row.group(1)] = date.group(1)
    recorded: dict[str, str] = {}
    for line in decisions.splitlines():
        date = re.search(r"Accepted by the human on (\d{4}-\d{2}-\d{2})", line)
        if date:
            for risk_id in re.findall(r"\b([A-Z]-\d+)\b", line):
                recorded[risk_id] = date.group(1)
    findings: list[Finding] = []
    for risk_id, date in sorted(accepted.items()):
        if risk_id not in recorded:
            findings.append(Finding("acceptances", "feature-2-decisions.md", f"{risk_id} is accepted in the risk register ({date}) but not in the decisions log"))
        elif recorded[risk_id] != date:
            findings.append(Finding("acceptances", "feature-2-decisions.md", f"{risk_id} dated {recorded[risk_id]} in the decisions log, {date} in the risk register"))
    for risk_id in sorted(set(recorded) - set(accepted)):
        findings.append(Finding("acceptances", "risk-assessment-report.md", f"{risk_id} is accepted in the decisions log but the risk register row has no acceptance"))
    return findings


def _file_index(root: Path) -> dict[str, list[str]]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=root, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {result.stderr.strip()}")
    index: dict[str, list[str]] = {}
    for path in result.stdout.splitlines():
        index.setdefault(Path(path).name, []).append(path)
    return index


def run_all(root: Path, workspace: str = WORKSPACE, strict_counts: bool = False) -> tuple[list[Finding], list[str]]:
    read = lambda rel: (root / rel).read_text(encoding="utf-8")  # noqa: E731
    stages = json.loads(read("pipeline/stages.json"))["stages"]
    findings = [
        *check_counts(read(f"{workspace}/validation-results.md"), read(f"{workspace}/risk-assessment-report.md")),
        *check_line_refs(read(f"{workspace}/traceability.md"), root, _file_index(root)),
        *check_stage_list(read("AGENTS.md"), [stage["id"] for stage in stages]),
        *check_acceptances(read(f"{workspace}/risk-assessment-report.md"), read("pipeline/decisions/feature-2-decisions.md")),
    ]
    checks = ["counts", "line-refs", "stage-list", "acceptances"]
    if strict_counts:
        findings += check_source_counts(read(f"{workspace}/validation-results.md"), root)
        checks.append("source-counts")
    return findings, checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", metavar="PATH", help="write a JSON verdict to PATH")
    parser.add_argument("--strict-counts", action="store_true", help="also compare the validation table with the test methods in the sources (review time)")
    args = parser.parse_args(argv)
    findings, checks = run_all(ROOT, strict_counts=args.strict_counts)
    report = {"verdict": "clean" if not findings else "findings", "checks": checks, "findings": [f.__dict__ for f in findings]}
    if args.report:
        target = ROOT / args.report
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for finding in findings:
        print(f"[{finding.check}] {finding.where}: {finding.message}", file=sys.stderr)
    print(f"doc-consistency: {report['verdict']}, {len(checks)} checks, {len(findings)} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())

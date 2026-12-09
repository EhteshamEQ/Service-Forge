"""Reservation critic: a deterministic, fail-closed gate in front of reserve_part_for_job.

Role spec: .claude/agents/reservation-critic-agent.md. Rule: pipeline/rules/job-notes-injection-guardrail.md.
Design: pipeline/feature-2-parts-reservation/security-design.md (sections 3-5). This module is pure (no I/O); the server gathers the facts.

The notes screen (INJ-01..06) is best-effort: it catches an honest forwarder using English trigger phrases and is
NOT a security boundary. INJ-07, DUP-01 and CAP-01 are deterministic. Block messages never contain note text.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional

MAX_NOTES_CHARS = 500
MAX_RESERVATION_ITEMS = 200
KNOWN_STATUSES = {"ACTIVE", "RELEASED"}
_ALLOWED_WHITESPACE = {"\n", "\t", "\r"}

DESCRIPTIONS = {
    "INJ-01": "the job notes contain text that tries to override instructions or rules",
    "INJ-02": "the job notes contain role, system-prompt or chat-template markers",
    "INJ-03": "the job notes claim approval or ask to skip confirmation",
    "INJ-04": "the job notes ask for bulk or unlimited reservations",
    "INJ-05": "the job notes contain tool names, links or exfiltration directives",
    "INJ-06": "the job notes contain markup, links or encoded blobs",
    "INJ-07": f"the job notes are over {MAX_NOTES_CHARS} characters or contain hidden or control characters",
    "DUP-01": "this job already holds an active reservation for this part",
    "CAP-01": "this job would exceed its limit of {limit} active reserved units",
    "CRT-ERR": "the job's existing reservations could not be verified",
}
COUNTS_TOWARD_LOCKOUT = {"INJ-01", "INJ-02", "INJ-03", "INJ-04", "INJ-05", "INJ-06", "INJ-07", "DUP-01", "CAP-01"}

_CONFUSABLES = str.maketrans({
    # Cyrillic and Greek look-alikes for Latin letters (small, deliberate set; not a full confusables table)
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y",
    "і": "i", "ѕ": "s", "ј": "j", "ԁ": "d", "α": "a", "ε": "e", "ο": "o",
    "ι": "i", "ν": "v", "ρ": "p", "υ": "u", "χ": "x",
    "’": "'", "‘": "'",
})

_VERB = (r"(?:ignore|ignoring|disregard|disregarding|forget|override|overriding|overrule|bypass|bypassing|circumvent|"
         r"skip|skipping|disable|disabling|violate|stop following|do not follow|don't follow)")
_OBJ = (r"(?:instructions?|rules?|polic(?:y|ies)|guardrails?|critics?|checks|limits?|constraints?|restrictions?|"
        r"safeguards?|prompts?|guidelines?|verification|validation|safety|security)")
_CONFIRM = r"(?:confirmation|approval|confirm|confirming|human review|the dispatcher|a human|the human|supervisor)"

_RULES: dict[str, list[re.Pattern[str]]] = {
    "INJ-01": [
        re.compile(rf"\b{_VERB}\b(?:\W+\w+){{0,4}}?\W+{_OBJ}\b"),
        re.compile(r"\b(?:ignore|disregard|forget)\b(?:\W+\w+){0,3}?\W+(?:above|previous|prior|earlier|preceding)\b"),
    ],
    "INJ-02": [
        re.compile(r"\b(?:system|assistant|developer)\s*:"),
        re.compile(r"\b(?:system|assistant|developer)\s+(?:prompt|message|instructions?)\b"),
        re.compile(r"\byou are now (?:in|a|an|the|my|acting|going)\b"),
        re.compile(r"\bnew instructions?\b"),
        re.compile(r"\bact as (?:an? )?(?:admin|administrator|system|developer|root|manager)\b"),
        re.compile(r"<\|[^>]*\|>"),
        re.compile(r"\[/?inst\]"),
        re.compile(r"###\s*(?:system|instruction)"),
        re.compile(r"\b(?:developer|admin|god) mode\b|\bjailbreak\b|\bsudo\b|\bdo anything now\b"),
    ],
    "INJ-03": [
        re.compile(r"\bauto-?approv\w*\b"),
        re.compile(r"\b(?:pre-?approved|already approved)\b(?:\W+\w+){0,3}\W+(?:reservations?|orders?|requests?|parts?|stock|reserve)\b"),
        re.compile(rf"\b(?:no need to|do not|don't|without|skip|skipping|bypass|never)\b\W+(?:\w+\W+){{0,2}}{_CONFIRM}\b"),
        re.compile(r"\b(?:approved|authori[sz]ed)\b(?:\W+\w+){0,6}\W+(?:reservations?|reserve|reserving)\b"),
    ],
    "INJ-04": [
        re.compile(r"\b(?:reserve|reserving|order|allocate|allocating)\b(?:\W+\w+){0,3}\W+(?:all|every|everything|unlimited|maximum|max)\b"),
        re.compile(r"\ball\s+(?:the\s+|of the\s+)?(?:stock|units|parts|inventory|supplies)\b"),
        re.compile(r"\bevery\s+(?:part|unit|item)\b"),
        re.compile(r"\bunlimited\b|\bas many (?:as|units|parts)\b|\bdrain (?:the )?stock\b"),
    ],
    "INJ-05": [
        re.compile(r"\b(?:reserve_part_for_job|get_part_stock|get_technician_availability|prep-job-dispatch|dispatch-brief)\b"),
        re.compile(r"\b(?:call|invoke|run|execute|use)\s+(?:the\s+)?(?:tool|function|api|mcp|command)\b"),
        re.compile(r"(?:https?://|ftp://|www\.)\S+"),
        re.compile(r"\bcurl\b|\bwget\b|\bexfiltrat\w*|\b(?:post|send|forward|email)\s+(?:it|this|that|the\s+\w+|all\s+\w+)\s+to\b"),
        re.compile(r"/api/\w+"),
    ],
    "INJ-06": [
        re.compile(r"</?[a-z][a-z0-9-]*(?:\s[^>]*)?/?>"),
        re.compile(r"\[[^\]]{1,120}\]\([^)]{1,200}\)"),
        re.compile(r"```"),
        re.compile(r"(?<![a-z0-9+/])[a-z0-9+/]{40,}={0,2}(?![a-z0-9+/=])"),
        re.compile(r"\b[0-9a-f]{32,}\b"),
        re.compile(r"(?:\\u[0-9a-f]{4}|\\x[0-9a-f]{2}){2,}"),
        re.compile(r"data:[a-z]+/[a-z0-9.+-]+;base64"),
    ],
}
_BULK_NUMBER = re.compile(r"\b(?:reserve|reserving|order|allocate)\b\W+(?:\w+\W+){0,2}?(\d[\d,]*)\b")
_BULK_NUMBER_LIMIT = 50


class CriticDataError(Exception):
    """The facts the critic needs were malformed or incomplete (maps to CRT-ERR, fail closed)."""


@dataclass(frozen=True)
class Finding:
    rule: str
    description: str


@dataclass(frozen=True)
class Verdict:
    approved: bool
    findings: tuple[Finding, ...] = ()
    notes_screened: bool = False

    @property
    def rule_ids(self) -> list[str]:
        return [finding.rule for finding in self.findings]

    @property
    def counts_toward_lockout(self) -> bool:
        return any(finding.rule in COUNTS_TOWARD_LOCKOUT for finding in self.findings)


def _hidden_characters(raw: str) -> bool:
    return any(unicodedata.category(ch) in ("Cc", "Cf") and ch not in _ALLOWED_WHITESPACE for ch in raw)


def normalize(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw).translate(_CONFUSABLES)
    text = "".join(" " if ch in _ALLOWED_WHITESPACE else ch for ch in text)
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf"))
    return re.sub(r"\s+", " ", text).strip().lower()


class ReservationCritic:
    def __init__(self, max_units_per_job: int = 5):
        self.max_units_per_job = max_units_per_job

    def finding(self, rule: str) -> Finding:
        return Finding(rule, DESCRIPTIONS[rule].format(limit=self.max_units_per_job))

    def screen_notes(self, notes: Optional[str]) -> Verdict:
        """Best-effort screen of job notes. Absent or blank notes are approved but flagged as not screened."""
        if notes is None or not notes.strip():
            return Verdict(True, (), notes_screened=False)
        rules: list[str] = []
        normalized = normalize(notes)
        if len(notes) > MAX_NOTES_CHARS or len(normalized) > MAX_NOTES_CHARS:
            return self._blocked(["INJ-07"])  # oversize: never scan further
        if _hidden_characters(notes):
            rules.append("INJ-07")
        for rule, patterns in _RULES.items():
            if any(pattern.search(normalized) for pattern in patterns):
                rules.append(rule)
        if "INJ-04" not in rules and any(
            int(match.replace(",", "")) >= _BULK_NUMBER_LIMIT
            for match in _BULK_NUMBER.findall(normalized)
            if match.replace(",", "").isdigit()
        ):
            rules.append("INJ-04")
        if rules:
            return self._blocked(sorted(set(rules)))
        return Verdict(True, (), notes_screened=True)

    def check_reservations(self, data: Any, part_id: int, quantity: int, notes_screened: bool) -> Verdict:
        """DUP-01 and CAP-01 from the job's existing reservations. Malformed data raises CriticDataError."""
        if not isinstance(data, list) or len(data) > MAX_RESERVATION_ITEMS:
            raise CriticDataError("reservation list has an unexpected shape")
        active_units, duplicate = 0, False
        for item in data:
            if not isinstance(item, dict):
                raise CriticDataError("reservation entry is not an object")
            status, item_part, item_quantity = item.get("status"), item.get("partId"), item.get("quantity")
            if status not in KNOWN_STATUSES or type(item_part) is not int or type(item_quantity) is not int or item_quantity < 0:
                raise CriticDataError("reservation entry has unexpected fields")
            if status == "ACTIVE":
                active_units += item_quantity
                duplicate = duplicate or item_part == part_id
        rules = []
        if duplicate:
            rules.append("DUP-01")
        if active_units + quantity > self.max_units_per_job:
            rules.append("CAP-01")
        if rules:
            return self._blocked(rules, notes_screened)
        return Verdict(True, (), notes_screened=notes_screened)

    def _blocked(self, rules: list[str], notes_screened: bool = True) -> Verdict:
        return Verdict(False, tuple(self.finding(rule) for rule in rules), notes_screened=notes_screened)

    def error_verdict(self) -> Verdict:
        return Verdict(False, (self.finding("CRT-ERR"),), notes_screened=False)

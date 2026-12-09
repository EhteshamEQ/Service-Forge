"""Neutralises backend-originated text before it reaches the model (design: pipeline/feature-2-parts-reservation/security-design.md, section 6)."""

import re
import unicodedata
from typing import Any

NAME_LIMIT = 80
MESSAGE_LIMIT = 300
_WHITESPACE_CONTROLS = {"\t", "\n", "\r", "\x0b", "\x0c", "\x85", " ", " "}
ISO_LOCAL_DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,9})?)?$")


def sanitize_text(value: Any, limit: int) -> str:
    """Whitespace controls become spaces, other control/format characters (zero-width, bidi) are removed,
    whitespace is collapsed and the result is cut to `limit` characters."""
    text = "".join(" " if ch in _WHITESPACE_CONTROLS else ch for ch in str(value))
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf"))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def is_iso_local_date_time(value: Any) -> bool:
    return isinstance(value, str) and ISO_LOCAL_DATE_TIME.match(value) is not None

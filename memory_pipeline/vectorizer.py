"""Small deterministic text vectors for the local memory demonstration."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence

TOKEN_PATTERN = re.compile(r"[a-z0-9_]+", re.IGNORECASE)
VECTOR_DIMENSIONS = 256


def embed_text(text: str, dimensions: int = VECTOR_DIMENSIONS) -> list[float]:
    if dimensions < 8:
        raise ValueError("Vector dimensions must be at least 8.")

    vector = [0.0] * dimensions
    for token in TOKEN_PATTERN.findall(text.casefold()):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] & 1 else -1.0
        vector[index] += sign

    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude == 0:
        return vector
    return [value / magnitude for value in vector]


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Vectors must have the same dimensions.")

    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0

    dot_product = sum(a * b for a, b in zip(left, right))
    return dot_product / (left_norm * right_norm)

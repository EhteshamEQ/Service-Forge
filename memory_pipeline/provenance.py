"""Verify memory citations against repository files before use or persistence."""

from __future__ import annotations

from pathlib import Path


class SourceVerificationError(RuntimeError):
    """Raised when a memory's cited source cannot substantiate the stored excerpt."""


def verify_source_excerpt(
    repository_root: str | Path,
    source_path: str,
    source_excerpt: str,
    memory_id: str,
) -> None:
    root = Path(repository_root).resolve()
    source = (root / source_path).resolve()
    try:
        source.relative_to(root)
    except ValueError as error:
        raise SourceVerificationError(
            f"Memory {memory_id} cites a path outside the repository."
        ) from error
    if not source.is_file():
        raise SourceVerificationError(
            f"Memory {memory_id} source does not exist: {source_path}"
        )

    source_text = " ".join(source.read_text(encoding="utf-8").split()).casefold()
    expected_excerpt = " ".join(source_excerpt.split()).casefold()
    if not expected_excerpt or expected_excerpt not in source_text:
        raise SourceVerificationError(
            f"Memory {memory_id} excerpt is not present in {source_path}."
        )

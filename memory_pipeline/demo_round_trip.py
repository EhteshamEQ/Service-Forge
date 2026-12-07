"""Demonstrate a later pipeline call receiving retrieved memory as bounded context."""

from __future__ import annotations

from pathlib import Path

from memory_pipeline.read_path import MemoryRetriever
from memory_pipeline.seed_memory import DEFAULT_DATABASE, seed
from memory_pipeline.store import MemoryNamespace

DEMO_QUERY = (
    "For Feature 2 parts reservation, what technician travel-buffer decision from Feature 1 "
    "must remain unchanged?"
)


def run_demo(
    database_path: Path = DEFAULT_DATABASE,
    namespace: MemoryNamespace | None = None,
) -> dict[str, object]:
    active_namespace = namespace or MemoryNamespace("service-forge", "demo", "dev")
    seed(database_path, active_namespace)
    retrieved = MemoryRetriever(database_path).retrieve(
        DEMO_QUERY,
        active_namespace,
    )
    later_call_input = (
        "Task: Design Feature 2 parts reservation.\n\n"
        f"{retrieved.text}\n\n"
        "Answer using the approved memory and cite its source."
    )
    received_fact = "45-minute technician travel buffer" in later_call_input
    if not received_fact:
        raise RuntimeError("Later-call input did not receive the Feature 1 travel-buffer memory.")
    return {
        "query": DEMO_QUERY,
        "namespace": active_namespace.key,
        "later_call_input": later_call_input,
        "token_count": retrieved.token_count,
        "tokenizer": retrieved.tokenizer,
        "received_fact": received_fact,
        "external_model_called": False,
    }

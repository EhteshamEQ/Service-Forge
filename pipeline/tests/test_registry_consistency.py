"""Checks that the stage registry, the Coordinator, the agent files and the docs agree with each other."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / ".claude" / "agents"
COPILOT_AGENTS = ROOT / ".github" / "agents"
COORDINATOR = AGENTS / "pipeline-coordinator.md"


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not match:
        return {}
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        if value:
            fields[key.strip()] = value.strip()
    return fields


def _registry_agents() -> set[str]:
    stages = json.loads((ROOT / "pipeline" / "stages.json").read_text(encoding="utf-8"))["stages"]
    names: set[str] = set()
    for stage in stages:
        names.add(stage["owner"])
        names.update(stage.get("participants", []))
    return names


def _coordinator_agents() -> set[str]:
    tools = _frontmatter(COORDINATOR).get("tools", "")
    match = re.search(r"Agent\(([^)]*)\)", tools)
    return {item.strip() for item in match.group(1).split(",")} if match else set()


def _is_tombstone(path: Path) -> bool:
    return "superseded" in _frontmatter(path).get("description", "").lower()


class RegistryConsistencyTests(unittest.TestCase):
    def test_every_stage_owner_and_participant_has_a_live_agent_file(self) -> None:
        for name in sorted(_registry_agents()):
            with self.subTest(agent=name):
                path = AGENTS / f"{name}.md"
                self.assertTrue(path.is_file(), f"stages.json names '{name}' but {path} does not exist")
                self.assertEqual(name, _frontmatter(path).get("name"), f"{path} front matter name differs from its file name")
                self.assertFalse(_is_tombstone(path), f"stages.json names '{name}', which is marked superseded")

    def test_the_coordinator_can_dispatch_every_registry_agent(self) -> None:
        allowed = _coordinator_agents()
        self.assertTrue(allowed, "the Coordinator's tools line has no Agent(...) list")
        missing = _registry_agents() - allowed
        self.assertFalse(
            missing,
            f"the Coordinator's Agent(...) list in {COORDINATOR.name} lacks {sorted(missing)}: it cannot dispatch them",
        )

    def test_the_coordinator_lists_only_existing_live_agents(self) -> None:
        for name in sorted(_coordinator_agents()):
            with self.subTest(agent=name):
                path = AGENTS / f"{name}.md"
                self.assertTrue(path.is_file(), f"the Coordinator lists '{name}' but {path} does not exist")
                self.assertFalse(_is_tombstone(path), f"the Coordinator lists '{name}', which is marked superseded")

    def test_every_registry_agent_has_a_copilot_counterpart(self) -> None:
        for name in sorted(_registry_agents()):
            with self.subTest(agent=name):
                candidates = {f"{name}.agent.md", f"{name.removesuffix('-agent')}.agent.md"}
                self.assertTrue(
                    any((COPILOT_AGENTS / candidate).is_file() for candidate in candidates),
                    f"no .github/agents file for '{name}' (looked for {sorted(candidates)})",
                )

    def test_stage_dependencies_only_name_stages_in_the_registry(self) -> None:
        stages = json.loads((ROOT / "pipeline" / "stages.json").read_text(encoding="utf-8"))["stages"]
        ids = {stage["id"] for stage in stages}
        for stage in stages:
            for dependency in stage["dependsOn"]:
                self.assertIn(dependency, ids, f"{stage['id']} depends on unknown stage {dependency}")

    def test_documented_pipeline_paths_exist(self) -> None:
        """A backticked pipeline/... file path in an agent, skill or doc must exist (placeholders are skipped)."""
        sources = [
            *AGENTS.glob("*.md"),
            *COPILOT_AGENTS.glob("*.md"),
            *(ROOT / ".claude" / "skills").glob("*/SKILL.md"),
            *(ROOT / "pipeline" / "rules").glob("*.md"),
            ROOT / "AGENTS.md",
            ROOT / "CLAUDE.md",
            ROOT / "pipeline" / "orchestration.md",
        ]
        pattern = re.compile(r"`(pipeline/[A-Za-z0-9_./<>*-]+\.(?:md|json|py))`")
        placeholder = re.compile(r"[<>*]|feature-N|feature-3-example")
        stale: list[str] = []
        for source in sources:
            for reference in pattern.findall(source.read_text(encoding="utf-8")):
                if placeholder.search(reference):
                    continue
                if not (ROOT / reference).is_file():
                    stale.append(f"{source.relative_to(ROOT).as_posix()}: {reference}")
        self.assertEqual([], stale, "documents reference pipeline files that do not exist")


if __name__ == "__main__":
    unittest.main()

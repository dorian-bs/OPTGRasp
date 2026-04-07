"""Contract tests for cross-surface consistency of agentic infrastructure.

Role in runtime architecture:
    Validates that agent names, domain routing, and source paths remain
    synchronized across CLAUDE.md, agent files, prompts, and skills.
Key collaborators:
    - `CLAUDE.md`
    - `.github/agents/*.agent.md`
    - `.github/prompts/dispatch.prompt.md`
    - `.github/skills/focused-validation-router.skill.md`
Invariants and safety constraints:
    - Every active agent must be listed in CLAUDE.md agent specialization table.
    - Dispatch prompt must reference all active agents.
    - Validation router must cover all 5 runtime domains.
    - No stale flat src/*.py paths in prompts.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_frontmatter_field(path: Path, field: str) -> str | None:
    """Extract a frontmatter field value from a markdown file."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        return None
    for line in text[4:end].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if key.strip() == field:
            return value.strip().strip('"')
    return None


def _active_agent_names() -> dict[str, Path]:
    """Return {name: path} for all active agent files."""
    agents: dict[str, Path] = {}
    for path in sorted((REPO_ROOT / ".github" / "agents").glob("*.agent.md")):
        status = _parse_frontmatter_field(path, "status")
        if status and status.lower() == "archived":
            continue
        name = _parse_frontmatter_field(path, "name")
        if name:
            agents[name] = path
    return agents


class TestAgenticCrossSurfaceConsistency(unittest.TestCase):
    """Validate cross-surface consistency of agentic infrastructure."""

    def test_agent_names_in_claude_md_match_agent_files(self) -> None:
        """CLAUDE.md agent table must list names matching agent file 'name' fields."""
        claude_text = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        agent_names = _active_agent_names()

        for name in agent_names:
            self.assertIn(
                name, claude_text,
                f"Agent '{name}' from {agent_names[name].name} not found in CLAUDE.md",
            )

    def test_claude_md_agent_table_complete(self) -> None:
        """Every active agent file must have an entry in CLAUDE.md agent table."""
        claude_text = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        agent_names = _active_agent_names()

        for name in agent_names:
            self.assertIn(
                name, claude_text,
                f"Active agent '{name}' missing from CLAUDE.md agent table",
            )

    def test_dispatch_prompt_references_all_active_agents(self) -> None:
        """Dispatch prompt must mention all active agent names."""
        dispatch_path = REPO_ROOT / ".github" / "prompts" / "dispatch.prompt.md"
        if not dispatch_path.exists():
            self.skipTest("dispatch.prompt.md not found")

        dispatch_text = dispatch_path.read_text(encoding="utf-8")
        agent_names = _active_agent_names()

        for name in agent_names:
            self.assertIn(
                name, dispatch_text,
                f"Agent '{name}' not referenced in dispatch.prompt.md",
            )

    def test_validation_router_covers_all_domains(self) -> None:
        """Focused validation router must have routing rules for all 5 domains."""
        router_path = REPO_ROOT / ".github" / "skills" / "focused-validation-router.skill.md"
        if not router_path.exists():
            self.skipTest("focused-validation-router.skill.md not found")

        router_text = router_path.read_text(encoding="utf-8").lower()
        domains = ["control", "ui", "sensor", "optimization", "agentic"]

        for domain in domains:
            self.assertIn(
                domain, router_text,
                f"Validation router missing routing for '{domain}' domain",
            )

    def test_no_stale_flat_source_paths_in_prompts(self) -> None:
        """Prompts must not reference flat src/*.py paths (must use nested paths)."""
        stale_pattern = re.compile(r"`src/[a-z_]+\.py`")
        prompts_dir = REPO_ROOT / ".github" / "prompts"
        if not prompts_dir.exists():
            self.skipTest(".github/prompts/ not found")

        for path in sorted(prompts_dir.glob("*.prompt.md")):
            text = path.read_text(encoding="utf-8")
            matches = stale_pattern.findall(text)
            real_stale = [m for m in matches if "robot_grasp" not in m and "tests/" not in m]
            self.assertEqual(
                real_stale, [],
                f"{path.name}: stale flat source paths found: {real_stale}",
            )


if __name__ == "__main__":
    unittest.main()

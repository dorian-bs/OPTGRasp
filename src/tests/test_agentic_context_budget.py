"""Contract tests for agentic infrastructure context budget compliance.

Role in runtime architecture:
    Prevents context bloat by enforcing line count budgets on always-loaded
    configuration files that consume LLM context window on every session.
Key collaborators:
    - `CLAUDE.md`
    - `.github/agents/*.agent.md`
    - `.github/instructions/*.instructions.md`
    - `.github/skills/*.skill.md`
Invariants and safety constraints:
    - Total always-loaded config must stay under budget to preserve context efficiency.
    - Individual file budgets prevent any single file from dominating the window.
"""

from __future__ import annotations

import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def _line_count(path: Path) -> int:
    """Return the number of lines in a UTF-8 text file."""
    return len(path.read_text(encoding="utf-8").splitlines())


class TestAgenticContextBudget(unittest.TestCase):
    """Enforce line-count budgets on always-loaded agentic config files."""

    def test_claude_md_under_budget(self) -> None:
        """CLAUDE.md must stay under 200 lines to preserve context efficiency."""
        count = _line_count(REPO_ROOT / "CLAUDE.md")
        self.assertLessEqual(count, 200, f"CLAUDE.md is {count} lines (max 200)")

    def test_individual_agent_files_under_budget(self) -> None:
        """Each agent file must stay under 60 lines."""
        for path in sorted((REPO_ROOT / ".github" / "agents").glob("*.agent.md")):
            count = _line_count(path)
            self.assertLessEqual(
                count, 60,
                f"{path.name} is {count} lines (max 60)",
            )

    def test_individual_skill_files_under_budget(self) -> None:
        """Each skill file must stay under 30 lines."""
        for path in sorted((REPO_ROOT / ".github" / "skills").glob("*.skill.md")):
            count = _line_count(path)
            self.assertLessEqual(
                count, 30,
                f"{path.name} is {count} lines (max 30)",
            )

    def test_individual_instruction_files_under_budget(self) -> None:
        """Each instruction file must stay under 80 lines."""
        for path in sorted((REPO_ROOT / ".github" / "instructions").glob("*.instructions.md")):
            count = _line_count(path)
            self.assertLessEqual(
                count, 80,
                f"{path.name} is {count} lines (max 80)",
            )

    def test_copilot_instructions_under_budget(self) -> None:
        """`.github/copilot-instructions.md` must stay under 10 lines."""
        count = _line_count(REPO_ROOT / ".github" / "copilot-instructions.md")
        self.assertLessEqual(count, 10, f"copilot-instructions.md is {count} lines (max 10)")

    def test_total_always_loaded_config_under_budget(self) -> None:
        """Sum of CLAUDE.md + all agents + all instructions must stay under 400 lines."""
        total = _line_count(REPO_ROOT / "CLAUDE.md")
        for path in (REPO_ROOT / ".github" / "agents").glob("*.agent.md"):
            total += _line_count(path)
        for path in (REPO_ROOT / ".github" / "instructions").glob("*.instructions.md"):
            total += _line_count(path)
        self.assertLessEqual(
            total, 400,
            f"Total always-loaded config is {total} lines (max 400)",
        )


if __name__ == "__main__":
    unittest.main()

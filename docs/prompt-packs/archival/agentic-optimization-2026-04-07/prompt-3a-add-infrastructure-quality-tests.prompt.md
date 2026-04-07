---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, tests, context-budget, cross-surface, consistency]
decision: 3A
---

# Prompt 3A — Add Infrastructure Quality Tests

## Prompt Text

You are executing agentic optimization batch 3A.

Objective:
- Create new test files that enforce infrastructure quality contracts:
  context budget compliance and cross-surface consistency.
- These tests prevent silent drift between CLAUDE.md, agent files, prompts,
  skills, and the quality gate.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully (for agent table and test commands to validate against).
- Read `src/tests/test_agentic_markdown_governance_contract.py` fully (for test patterns).
- Read `.github/agentic-assets-registry.md` fully.
- Read `.github/skills/focused-validation-router.skill.md` fully.
- Read `.github/prompts/dispatch.prompt.md` fully.

Primary scope:
- `src/tests/test_agentic_context_budget.py` (CREATE)
- `src/tests/test_agentic_cross_surface_consistency.py` (CREATE)

## Problem Analysis

### No context budget enforcement
Agent files, CLAUDE.md, and instructions are loaded into every conversation.
Without a budget test, these files can bloat silently over time, degrading
context efficiency for every session.

### No cross-surface consistency checks
Agent names appear in CLAUDE.md, dispatch prompt, and agent files. Test commands
appear in CLAUDE.md, agents, dispatch, validation-router, and the gate. Source
paths appear in review prompt. None of these cross-references are validated
by existing tests, so they drift silently.

## Implementation Plan

### Step 1: Create `test_agentic_context_budget.py`

```python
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
        """CLAUDE.md must stay under 150 lines to preserve context efficiency."""
        count = _line_count(REPO_ROOT / "CLAUDE.md")
        self.assertLessEqual(count, 150, f"CLAUDE.md is {count} lines (max 150)")

    def test_individual_agent_files_under_budget(self) -> None:
        """Each agent file must stay under 70 lines."""
        for path in sorted((REPO_ROOT / ".github" / "agents").glob("*.agent.md")):
            count = _line_count(path)
            self.assertLessEqual(
                count, 70,
                f"{path.name} is {count} lines (max 70)",
            )

    def test_individual_skill_files_under_budget(self) -> None:
        """Each skill file must stay under 60 lines."""
        for path in sorted((REPO_ROOT / ".github" / "skills").glob("*.skill.md")):
            count = _line_count(path)
            self.assertLessEqual(
                count, 60,
                f"{path.name} is {count} lines (max 60)",
            )

    def test_total_always_loaded_config_under_budget(self) -> None:
        """Sum of CLAUDE.md + all agents + all instructions must stay under 800 lines."""
        total = _line_count(REPO_ROOT / "CLAUDE.md")
        for path in (REPO_ROOT / ".github" / "agents").glob("*.agent.md"):
            total += _line_count(path)
        for path in (REPO_ROOT / ".github" / "instructions").glob("*.instructions.md"):
            total += _line_count(path)
        self.assertLessEqual(
            total, 800,
            f"Total always-loaded config is {total} lines (max 800)",
        )


if __name__ == "__main__":
    unittest.main()
```

### Step 2: Create `test_agentic_cross_surface_consistency.py`

```python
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

# Standard YAML-ish frontmatter parser (reused from governance test pattern)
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

        # The agent table should contain all active agent names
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
            # Filter out legitimate nested paths that happen to match
            real_stale = [m for m in matches if "robot_grasp" not in m and "tests/" not in m]
            self.assertEqual(
                real_stale, [],
                f"{path.name}: stale flat source paths found: {real_stale}",
            )


if __name__ == "__main__":
    unittest.main()
```

## Validation

```bash
python -m pytest src/tests/test_agentic_context_budget.py src/tests/test_agentic_cross_surface_consistency.py -q
```

## Deliverables

1. `src/tests/test_agentic_context_budget.py` — 4 budget compliance tests
2. `src/tests/test_agentic_cross_surface_consistency.py` — 5 cross-surface consistency tests

## Checkpoint Summary Format

Report:
- Files created with line counts.
- Test results (pass/fail counts).
- Current budget numbers (CLAUDE.md lines, total config lines).
- Any budget violations found and fixed.

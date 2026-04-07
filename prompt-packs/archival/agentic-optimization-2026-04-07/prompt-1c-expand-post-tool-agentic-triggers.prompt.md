---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, governance, quality-gate, triggers]
decision: 1C
---

# Prompt 1C — Expand Post-Tool Gate Agentic Trigger Paths

## Prompt Text

You are executing agentic optimization batch 1C.

Objective:
- Expand the post-tool quality gate so governance tests trigger when ANY
  `.github/` agentic asset is modified, not just `.github/hooks/` files.
- Add test coverage for the new trigger paths.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `.github/hooks/scripts/post_tool_gate.py` lines 38-72 (TEST_SUITES definition).
- Read `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` fully.

Primary scope:
- `.github/hooks/scripts/post_tool_gate.py` (MODIFY)
- `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` (MODIFY)

## Problem Analysis

The `TEST_SUITES` list in `post_tool_gate.py` (lines 68-71) currently only
triggers governance tests when `.github/hooks/` files change:

```python
(  # agentic
    (".github/hooks/",),
    ("src/tests/test_agentic_markdown_governance_contract.py",),
),
```

This means editing agent definitions, prompts, skills, or instructions does NOT
trigger governance validation. An agent could introduce broken frontmatter,
stale links, or missing registry entries without detection.

## Implementation Plan

### Step 1: Expand agentic suite triggers

In `post_tool_gate.py`, replace lines 68-71:

```python
(  # agentic
    (".github/hooks/",),
    ("src/tests/test_agentic_markdown_governance_contract.py",),
),
```

with:

```python
(  # agentic
    (".github/hooks/", ".github/agents/", ".github/prompts/",
     ".github/skills/", ".github/instructions/",
     ".github/agentic-assets-registry.md"),
    (f"{_T}test_agentic_markdown_governance_contract.py",
     f"{_T}test_hook_markdown_and_agentic_integrity_gates.py"),
),
```

This ensures all 6 agentic asset categories trigger the full governance suite.
Note the use of the existing `_T` prefix variable for test paths.

### Step 2: Add trigger routing tests

Add 3 new tests to `TestGateHelpers` in
`test_hook_markdown_and_agentic_integrity_gates.py`:

```python
def test_select_pytest_targets_routes_agent_edits(self) -> None:
    """Route agent file edits to governance test suite."""
    module = _load_gate_module()
    targets = module._select_pytest_targets([".github/agents/control.agent.md"])
    self.assertTrue(
        any("test_agentic_markdown_governance_contract" in t for t in targets),
        "Agent edits must trigger governance tests",
    )

def test_select_pytest_targets_routes_skill_edits(self) -> None:
    """Route skill file edits to governance test suite."""
    module = _load_gate_module()
    targets = module._select_pytest_targets([".github/skills/focused-validation-router.skill.md"])
    self.assertTrue(
        any("test_agentic_markdown_governance_contract" in t for t in targets),
        "Skill edits must trigger governance tests",
    )

def test_select_pytest_targets_routes_instruction_edits(self) -> None:
    """Route instruction file edits to governance test suite."""
    module = _load_gate_module()
    targets = module._select_pytest_targets([".github/instructions/agentic-toolkit-governance.instructions.md"])
    self.assertTrue(
        any("test_agentic_markdown_governance_contract" in t for t in targets),
        "Instruction edits must trigger governance tests",
    )
```

## Validation

```bash
python -m pytest src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
```

## Deliverables

1. `.github/hooks/scripts/post_tool_gate.py` — expanded agentic trigger paths
2. `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` — 3 new routing tests

## Checkpoint Summary Format

Report:
- Files modified with line counts (before/after).
- Test results (pass/fail counts).
- Confirm all 6 agentic path prefixes now trigger governance tests.

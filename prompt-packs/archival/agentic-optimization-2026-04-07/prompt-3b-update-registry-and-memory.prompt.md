---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, registry, memory, cleanup]
decision: 3B
---

# Prompt 3B — Update Registry and Restructure MEMORY.md

## Prompt Text

You are executing agentic optimization batch 3B.

Objective:
- Update the agentic assets registry with all new assets created in this prompt pack.
- Restructure MEMORY.md to remove CLAUDE.md duplication and add session-useful sections.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `.github/agentic-assets-registry.md` fully.
- Read `~/.claude/projects/-Users-dorianbesson-EDOC-OPT/memory/MEMORY.md` fully.
- Read `CLAUDE.md` fully (to identify duplicated content in MEMORY.md).

Primary scope:
- `.github/agentic-assets-registry.md` (MODIFY)
- `~/.claude/projects/-Users-dorianbesson-EDOC-OPT/memory/MEMORY.md` (MODIFY)

## Problem Analysis

### Registry out of sync
The registry doesn't list several new assets created by this prompt pack:
- `.github/hooks/scripts/pre_tool_safety_gate.py` (from 1B)
- `.claude/settings.json` (from 1A)
- `.claude/commands/validate.md` (from 1A)
- `.claude/commands/dispatch.md` (from 1A)
- `docs/ui.md` (from 2C)
- `src/tests/test_agentic_context_budget.py` (from 3A)
- `src/tests/test_agentic_cross_surface_consistency.py` (from 3A)

### MEMORY.md duplicates CLAUDE.md
Lines 27-31 ("Project Overview" section) duplicate the architecture summary
already in CLAUDE.md. Lines 16-19 ("Documentation" section) duplicate the
Key Paths table. This wastes 10+ lines of always-loaded context.

### Missing session-useful sections
MEMORY.md lacks "Session Learnings" (persistent notes from past experience)
and "Last Known Good State" (baseline for new sessions).

## Implementation Plan

### Step 1: Update `.github/agentic-assets-registry.md`

Add new entries under appropriate sections:

Under "## Hooks":
```markdown
- `.github/hooks/scripts/pre_tool_safety_gate.py` — PreToolUse destructive operation blocker
```

Update the existing Hooks config entry to clarify scope:
```markdown
- `.github/hooks/python-documentation-quality.json` — hook pipeline config (PreToolUse + PostToolUse)
```

Add a new "## Project Config" section after Core:
```markdown
## Project Config

- `.claude/settings.json` — project permission allow/deny lists
- `.claude/commands/validate.md` — validation slash command (domain-focused test runner)
- `.claude/commands/dispatch.md` — dispatch slash command (task routing to specialist agents)
```

Under "## Documentation":
```markdown
- `docs/ui.md` — UI subsystem architecture (dashboard, SharedState, physics thread)
```

Add a new "## Infrastructure Tests" section after Workflows:
```markdown
## Infrastructure Tests

- `src/tests/test_agentic_context_budget.py` — context budget compliance
- `src/tests/test_agentic_cross_surface_consistency.py` — cross-surface consistency
```

Update `updated` frontmatter to `2026-04-07`.

### Step 2: Restructure MEMORY.md

Replace the entire file with a lean, non-duplicative version:

```markdown
# OPT Project Memory

## Agentic Setup (updated 2026-04-07)

- `CLAUDE.md` = primary entry point (behavioral directives + layered loading + canonical test commands)
- `.claude/settings.json` = project permissions (allow/deny)
- `.claude/commands/` = slash commands (validate, dispatch)
- `.github/agents/` = 6 domain agents with hand-off, failure modes, context budgets
- `.github/prompts/` = 2 prompts (dispatch + review)
- `.github/skills/` = 4 skills with concrete examples
- `.github/instructions/` = 2 instructions (governance + python docs)
- `.github/hooks/` = PreToolUse (safety) + PostToolUse (governance + docs + tests)
- `.github/agentic-assets-registry.md` = single asset index

## Key Conventions
- Tests: `src/tests/`, 430+ tests, Python 3.13, `python -m pytest src/tests -q`
- 4 pre-existing failures in test_optimization_fitness_components.py (unrelated)
- venv at `.venv/`, activate before running tests
- Agent files must stay under 70 lines; CLAUDE.md under 150 lines

## Session Learnings
- CLAUDE.md is the single canonical source for test commands — do not duplicate elsewhere.
- Always check `docs/ui.md` before modifying dashboard or SharedState code.
- PreToolUse hook blocks destructive ops — if a legitimate destructive op is needed, confirm with user.
- Governance tests trigger on ALL `.github/` edits (agents, prompts, skills, instructions, hooks).
- DearPyGui item tags are API contracts — never rename without explicit migration.

## Last Known Good State
- Test suite: 430+ tests, 4 known failures in test_optimization_fitness_components.py
- Branch: alphaVersion
- Python: 3.13
- Agentic infrastructure: fully optimized (prompt pack 2026-04-07 complete)
```

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q

# Verify registry includes new assets
python -c "
text = open('.github/agentic-assets-registry.md').read()
for asset in ['pre_tool_safety_gate.py', '.claude/settings.json', 'docs/ui.md',
              'test_agentic_context_budget.py', 'test_agentic_cross_surface_consistency.py']:
    assert asset in text, f'Registry missing: {asset}'
print('Registry fully updated')
"
```

## Deliverables

1. `.github/agentic-assets-registry.md` — updated with all new assets
2. `~/.claude/projects/-Users-dorianbesson-EDOC-OPT/memory/MEMORY.md` — restructured

## Checkpoint Summary Format

Report:
- Assets added to registry (count).
- MEMORY.md line count (before/after).
- Sections removed/added in MEMORY.md.
- Governance test results.

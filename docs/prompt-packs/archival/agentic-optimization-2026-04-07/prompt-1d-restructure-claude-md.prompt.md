---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, claude-md, context-efficiency, directives]
decision: 1D
---

# Prompt 1D — Restructure CLAUDE.md for LLM Context Efficiency

## Prompt Text

You are executing agentic optimization batch 1D.

Objective:
- Add behavioral directives at the top of CLAUDE.md (where LLM attention is highest).
- Add layered loading guidance to prevent speculative over-reading.
- Add known issues/pitfalls section to prevent repeat mistakes.
- Mark the test commands section as the canonical source.
- Add an entry point directive for agent orientation.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/architecture.md` lines 1-30 (for cross-reference accuracy).

Primary scope:
- `CLAUDE.md` (MODIFY)

## Problem Analysis

CLAUDE.md is loaded into every conversation's context. Content at the top
receives disproportionate LLM attention (primacy bias). Currently:

1. No negative constraints ("Do NOT") — agents learn boundaries by trial/error.
2. No layered loading guidance — agents speculatively read all docs before starting.
3. No known issues — agents waste time debugging pre-existing test failures.
4. Test commands are duplicated across 5 surfaces with no canonical designation.
5. No explicit entry-point directive — agents may skip CLAUDE.md for agent files.

## Implementation Plan

### Step 1: Add entry point callout and behavioral directives after title

Insert immediately after `# OPT — Tactile Grasp Simulation` (line 1):

```markdown
> **LLM Agent Entry Point**: This file is your starting point. Read it fully
> before any task. For domain work, also read the relevant doc from Key Paths.

## Behavioral Directives
- Do NOT reduce sensing or control realism for speed gains.
- Do NOT call DearPyGui item APIs from worker threads.
- Do NOT use `print()` for diagnostics — use `log_event()` from `robot_grasp.config.runtime_logging`.
- Do NOT modify SharedState without lock protection.
- Do NOT add backward-compatibility shims — fix the interface directly.
- Do NOT read more than 5 files before starting implementation — load on demand.
```

### Step 2: Add layered loading section after Key Paths

Insert after the Key Paths table (after line 36):

```markdown
## Layered Loading
- **Always read**: This file (`CLAUDE.md`) — invariants, structure, commands.
- **Read before editing domain code**: The relevant `docs/` file for the touched domain.
- **Read on demand**: Source files for the specific modules being changed.
- **Do not pre-read**: Other agents' source modules, unrelated docs, test files (read only when debugging).
```

### Step 3: Add canonical source annotation to Test Commands

Change `## Test Commands` (line 63) to:

```markdown
## Test Commands (Canonical Source)

All agents, skills, and prompts reference this section.
Do not duplicate these commands in other files.
```

### Step 4: Add Known Issues section after Python Conventions

Insert after the Python Conventions section (after line 103):

```markdown
## Known Issues
- 4 pre-existing failures in `test_optimization_fitness_components.py` — do not block on these.
- CasADi QP solver may return stale solutions when horizon parameters change mid-run — always trigger a controller reset.
- DearPyGui item tags are API contracts — renaming tags breaks persistence and must be migrated explicitly.
- Sensor sign conventions differ between model families — check `docs/sensing.md` before modifying inference paths.
```

### Step 5: Verify total line count

After all insertions, CLAUDE.md should be approximately 140-148 lines.
Verify it stays under 150 lines as per the context budget guardrail.

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
python -c "
text = open('CLAUDE.md').read()
for section in ['Behavioral Directives', 'Layered Loading', 'Known Issues', 'Canonical Source', 'Agent Entry Point']:
    assert section in text, f'Missing: {section}'
lines = len(text.splitlines())
assert lines <= 150, f'CLAUDE.md too long: {lines} lines (max 150)'
print(f'CLAUDE.md validated: {lines} lines, all sections present')
"
```

## Deliverables

1. `CLAUDE.md` — restructured with 4 new sections, under 150 lines

## Checkpoint Summary Format

Report:
- Line count before and after.
- New sections added.
- Confirm governance tests pass.
- Confirm total under 150-line budget.

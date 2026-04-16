---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, tests, run-scripts, module-docstrings]
decision: 3A
---

# Prompt 3A — Test + Run Script Module Docstrings

## Prompt Text

You are executing documentation overhaul batch 3A.

Prerequisite: Phase 2 must be complete (all source files annotated).

Objective:
- Add one-line module docstrings to all 46 test files.
- Add module docstrings with Usage sections to all 19 run scripts.
- Do NOT modify test logic, assertions, or function-level documentation.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.

Primary scope:
- `src/tests/*.py` — 46 files (MINOR MODIFY — add module docstring only)
- `run/**/*.py` — 19 files (MINOR MODIFY — add module docstring only)

## Test File Convention

Add a one-line module docstring to each test file that identifies what it tests:

```python
"""Tests for robot_grasp.config.xml.builder."""
```

Rules:
- One line only. No multi-line docstrings for test files.
- Reference the full module path being tested.
- If a test file covers multiple modules, list the primary module.
- If a test file already has a module docstring, verify it's accurate and leave it.
- Do NOT add docstrings to individual test functions.
- Do NOT add type annotations to test functions.
- Do NOT modify test assertions or logic.

## Run Script Convention

Add a module docstring with a one-line summary and Usage section:

```python
"""Profile unified architecture performance.

Usage:
    python run/architecture/profilers/profile_unified.py [--options]
"""
```

Rules:
- First line: imperative summary of what the script does.
- Usage section: show the command line invocation.
- If the script already has a module docstring, verify and enhance if needed.
- Do NOT modify script logic.

## File Lists

### Test files (src/tests/)
Find all `.py` files, read the first few lines of each to check for existing
module docstrings. For files without one, add the one-liner. For files with one,
verify accuracy.

### Run scripts (run/)
Find all `.py` files in all subdirectories. Add module docstrings following the
convention above.

## Validation

```bash
# Quick syntax check — ensure no docstrings broke imports
python -c "import src.tests" 2>&1 || true
python -m pytest src/tests -q --co -q 2>&1 | tail -5
```

## Deliverables

1. 46 test files with accurate module docstrings.
2. 19 run scripts with module docstrings including Usage sections.
3. No test logic or assertions modified.

## Checkpoint Summary Format

Report: files modified, test files with new docstrings, run scripts with new docstrings,
test collection output (all tests still discovered), deviations from plan.

---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, consistency, style, sweep]
decision: 3B
---

# Prompt 3B — Cross-Codebase Consistency Sweep

## Prompt Text

You are executing documentation overhaul batch 3B.

Prerequisite: Phase 2 must be complete (all source files annotated by 2A/2B/2C).

Objective:
- Ensure uniform documentation style across the entire codebase.
- Fix any remaining `Optional[X]` → `X | None` conversions.
- Verify all `__init__.py` files have at minimum a one-sentence docstring.
- Remove stale or inaccurate "Key collaborators" entries.
- Ensure no "Execute X" or "Implement X behavior" placeholders survived from earlier prompts.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.

Primary scope: All 88 source files in `src/robot_grasp/`.

## Sweep Checklist

### 1. Placeholder Elimination Sweep
Search across all source files for these patterns:
```
"Execute "
"Implement "
" behavior."
```
Any matches that are docstrings (not regular string content) must be replaced.
This is the safety net for any placeholders missed by Phase 1-2 prompts.

### 2. Type Annotation Style Unification
Search for `Optional[` and `Union[` in source files. Convert all to `X | None`
and `X | Y` syntax. Remove unused `Optional` and `Union` imports from `typing`.

Search for functions missing `-> ` in their signature:
```python
def function_name(params):  # missing return type
```
Add return types to any stragglers.

### 3. Module Docstring Accuracy Sweep
For each source file:
1. Verify the "Key collaborators" section lists only symbols actually imported/used.
2. Verify the "Role in runtime architecture" is file-specific (not generic boilerplate).
3. Verify the "Invariants and safety constraints" mentions constraints relevant to
   this specific module.

Key files known to have boilerplate issues:
- `config/scenarios/models.py` — inaccurate collaborators (should be fixed by 1A, verify)
- ~8 control files sharing identical invariant text (should be fixed by 1B, verify)
- `config/xml/builder.py` and `config/xml/parser.py` — generic "Role" text (should be fixed by 1A, verify)

### 4. `__init__.py` Compliance
Verify every `__init__.py` in the project has at minimum a one-sentence docstring.
Known non-compliant files (should be fixed by 2A/2B, verify):
- `ui/dashboard/analysis/__init__.py`
- `ui/dashboard/interaction/__init__.py`

### 5. Docstring Style Consistency
Spot-check 10-15 files across different modules for:
- Imperative mood in summaries (not "This function returns" but "Return")
- No type info duplicated in docstrings (types live in signatures)
- Google-style Args/Returns/Raises formatting (not NumPy or reST style)
- Consistent one-line summary format (no trailing period)

### 6. Stale Comment Cleanup
Check for inline comments that reference removed code or outdated behavior.
Only remove comments that are provably stale — when in doubt, leave them.

## Process

1. Run automated searches for patterns (grep for "Execute ", "Implement ", "Optional[", etc.).
2. Fix any remaining issues found.
3. Do a sampling-based quality check on 15-20 files across all modules.
4. Run the full test suite as final validation.

## Validation

```bash
# Full test suite
python -m pytest src/tests -q

# Grep for remaining placeholders (should return nothing)
grep -rn '"Execute ' src/robot_grasp/ --include="*.py" || echo "No Execute placeholders"
grep -rn '"Implement ' src/robot_grasp/ --include="*.py" || echo "No Implement placeholders"
grep -rn 'Optional\[' src/robot_grasp/ --include="*.py" || echo "No Optional[ remaining"
```

## Deliverables

1. Zero placeholder docstrings remaining across entire codebase.
2. Zero `Optional[X]` / `Union[X, Y]` usages remaining.
3. All module docstring sections verified for accuracy.
4. All `__init__.py` files have docstrings.
5. Consistent docstring style across all modules.
6. Full test suite passing.

## Checkpoint Summary Format

Report: files modified, placeholders found and fixed, Optional/Union conversions,
module docstring accuracy fixes, style inconsistencies corrected, full test suite output,
deviations from plan.

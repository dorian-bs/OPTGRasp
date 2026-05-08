---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, validation, claude-md, conventions, final]
decision: 4A
---

# Prompt 4A — Final Validation + Convention Update

## Prompt Text

You are executing documentation overhaul batch 4A (final).

Prerequisite: ALL Phase 1, 2, and 3 prompts must be complete.

Objective:
- Run the full test suite and verify no regressions.
- Update `CLAUDE.md` Python Conventions section with the new documentation standard.
- Produce a final audit summary confirming all success criteria are met.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.

Primary scope:
- `CLAUDE.md` (MODIFY — update Python Conventions section)
- Full test suite validation

## Task 1: Full Test Suite Validation

```bash
python -m pytest src/tests -q
```

Expected: All tests pass except the 4 pre-existing failures in
`test_optimization_fitness_components.py`. If any NEW failures appear, investigate
and fix the documentation-only changes that caused them (likely an import issue
from adding `from __future__ import annotations` or removing an `Optional` import).

## Task 2: Update CLAUDE.md Python Conventions

Replace the current "Python Conventions" section in `CLAUDE.md` with the following
updated version. Keep it concise — CLAUDE.md must stay under 150 lines total.

The updated conventions should capture:

```markdown
## Python Conventions
- Module docstrings: one-line summary + "Role in runtime architecture:", "Key collaborators:",
  "Invariants and safety constraints:" (except `__init__.py` which needs minimum one-sentence)
- Class docstrings: imperative one-line summary + purpose/lifecycle (never "Implement X behavior")
- Function/method docstrings: imperative one-line summary, Google-style Args/Returns/Raises
  (never "Execute X" or "This function does X")
- Type annotations: all function parameters and return types annotated
- Type style: `X | None` (not `Optional[X]`), `X | Y` (not `Union[X, Y]`)
- Public + protected symbols require docstrings; private only when > 15 lines or non-obvious
- No type duplication in docstrings — types live in signatures
- Use structured logging, not print()
```

If the current CLAUDE.md is already at 150 lines, compress other sections slightly
to fit the updated conventions. Do not exceed 150 lines.

## Task 3: Spot-Check Audit

Randomly sample 5 files from each module group and verify:
1. Module docstring has three sections with file-specific content
2. All public/protected methods have meaningful docstrings
3. All function signatures have full type annotations
4. No "Execute X" or "Implement X behavior" placeholders
5. `X | None` used consistently (no `Optional`)

Sample groups:
- 5 from config/ + simulator/
- 5 from robotics/
- 5 from optimization/
- 5 from ui/dashboard/
- 5 from ui/runtime/

## Task 4: Final Audit Report

Produce a summary document as your output:

```markdown
# Documentation Overhaul — Final Audit

## Test Results
- Total tests: [N]
- Passed: [N]
- Failed: [N] (all pre-existing)
- New failures: [N]

## Coverage Metrics
- Source files with module docstrings: [N]/88
- Source files with three-section docstrings: [N]/88
- Public/protected methods with docstrings: ~[N]% (estimate from spot-check)
- Functions with full type annotations: ~[N]% (estimate from spot-check)
- Remaining placeholder docstrings: [N]
- Remaining Optional[X] usages: [N]

## CLAUDE.md Updated
- [Yes/No]
- Line count: [N] (must be ≤ 150)

## Success Criteria Checklist
1. [ ] Every source file has module docstring with three sections
2. [ ] Zero placeholder docstrings
3. [ ] Every public/protected symbol has meaningful docstring
4. [ ] Every function signature fully type-annotated
5. [ ] Modern X | None syntax used consistently
6. [ ] All __init__.py files have docstrings
7. [ ] All test files have module docstrings
8. [ ] Full test suite passes (same as before)
9. [ ] CLAUDE.md updated with new conventions
```

## Validation

```bash
# Final full suite
python -m pytest src/tests -q

# Final placeholder check
grep -rn '"Execute ' src/robot_grasp/ --include="*.py" | wc -l
grep -rn '"Implement ' src/robot_grasp/ --include="*.py" | wc -l
grep -rn 'Optional\[' src/robot_grasp/ --include="*.py" | wc -l
```

## Deliverables

1. Full test suite results confirming no regressions.
2. Updated `CLAUDE.md` with new Python Conventions.
3. Final audit report with coverage metrics.
4. Prompt pack can be archived to `docs/prompt-packs/archival/`.

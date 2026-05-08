---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, dashboard, analysis, optimization-mixin, plotting, persistence]
decision: 2A
---

# Prompt 2A — Dashboard Analysis Mixin Annotations

## Prompt Text

You are executing documentation overhaul batch 2A.

Prerequisite: Phase 1 must be complete (module docstrings and conventions established).

Objective:
- Add meaningful docstrings and type annotations to the three dashboard analysis mixin files.
- These are the largest files in the project and have the worst documentation coverage.
- Replace all "Implement X behavior" class docstrings.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/ui.md` for dashboard architecture, mixin composition, DPG tag contract.

Primary scope:
- `src/robot_grasp/ui/dashboard/analysis/__init__.py` (MODIFY — add three-section docstring)
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` (MAJOR MODIFY — 4152 lines, ~106 methods)
- `src/robot_grasp/ui/dashboard/analysis/plotting.py` (MAJOR MODIFY — ~1696 lines)
- `src/robot_grasp/ui/dashboard/analysis/persistence.py` (MAJOR MODIFY — ~539 lines)

## Strategy for Large Mixin Files

These files are extremely large. Apply the documentation convention with appropriate
depth calibration:

**For optimization.py (4152 lines, ~106 methods):**
1. Replace class docstring with: purpose, what subsystem it owns, UIManager host reference.
2. Add return type `-> None` to every method that has no return (vast majority of callbacks).
3. For DPG callbacks (methods triggered by widget events): one-line docstring stating
   which widget/event triggers them. Example:
   `"""Handle CMA-ES population size slider change."""`
4. For algorithm methods (fitness computation, candidate evaluation): fuller docstring
   with Args/Returns.
5. For internal wiring methods (those that set up widget callbacks): one-line summary.
6. Group methods by concern using section comments if not already present.

**For plotting.py (~1696 lines):**
1. Replace class docstring.
2. Each plot setup/update method gets a one-liner identifying which plot type it serves.
3. Helper methods that compute plot data get Args/Returns.

**For persistence.py (~539 lines):**
1. Replace class docstring.
2. Each save/load method gets a docstring stating what data it persists and the format.

## Method Docstring Depth Guide for Dashboard Mixins

| Method pattern | Docstring depth |
|---------------|----------------|
| `_build_*` (widget construction) | "Build the [section name] widget group." |
| `_on_*` / `_handle_*` (DPG callbacks) | "Handle [widget] [event] — [effect]." |
| `_sync_*` (state synchronization) | "Synchronize [target] from [source]." |
| `_apply_*` (side-effect methods) | "Apply [change] to [target]." |
| `_update_*_plot` (plot refresh) | "Update [plot name] with current data." |
| `_request_*` (async requests) | "Request [action] from physics thread." |
| `_evaluate_*` / `_compute_*` | Full docstring with Args/Returns |
| `_save_*` / `_load_*` / `_restore_*` | "Persist/restore [data] to/from [location]." |

## Type Annotation Strategy for Mixins

Dashboard mixin methods primarily:
- Take `self` and DPG callback args (`sender`, `app_data`, `user_data`)
- Return `None`

Standard callback signature:
```python
def _on_slider_change(self, sender: int, app_data: float, user_data: object | None = None) -> None:
```

For methods that don't follow the callback pattern, annotate all parameters individually.
For return types:
- Most methods return `None` — add `-> None`
- Methods returning computed values: annotate with specific types

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

## Deliverables

1. `analysis/__init__.py` with three-section docstring.
2. `optimization.py`: ~106 methods with docstrings, class docstring replaced, return types on all methods.
3. `plotting.py`: All methods with docstrings, class docstring replaced.
4. `persistence.py`: All methods with docstrings, class docstring replaced.
5. Zero "Implement X behavior" placeholders remaining.

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.

---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, dashboard, interaction, controls, layout, camera, runtime-mixin]
decision: 2B
---

# Prompt 2B — Dashboard Interaction Mixin Annotations

## Prompt Text

You are executing documentation overhaul batch 2B.

Prerequisite: Phase 1 must be complete.

Objective:
- Add meaningful docstrings and type annotations to the four dashboard interaction mixin files.
- Replace all "Implement X behavior" class docstrings.
- Fix the `interaction/__init__.py` missing three-section docstring.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/ui.md` for dashboard architecture, DPG tag contract, callback flow.

Primary scope:
- `src/robot_grasp/ui/dashboard/interaction/__init__.py` (MODIFY — add three-section docstring)
- `src/robot_grasp/ui/dashboard/interaction/controls.py` (MAJOR MODIFY — 1802 lines, ~67 methods, 0% coverage)
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MAJOR MODIFY — 1762 lines, ~9 methods)
- `src/robot_grasp/ui/dashboard/interaction/runtime.py` (MODIFY — ~916 lines)
- `src/robot_grasp/ui/dashboard/interaction/camera.py` (MODIFY — ~180 lines)

## Detailed Task List

### interaction/controls.py — HIGHEST PRIORITY
1802 lines, ~67 methods, zero docstrings. This file manages ALL dashboard control
widget callbacks and state synchronization.

1. Replace class docstring: `"""Implement UIControlsMixin behavior."""` → meaningful
   description of what this mixin owns (control widget callbacks, state sync, DPG wiring).
2. Categorize methods and add docstrings:
   - Widget construction: `_build_*` → "Build the [section] widget group."
   - State setters: `_set_*` → "Set [field] and trigger side effects." or
     "Update SharedState [field] with validation."
   - Callback handlers: `_on_*` → "Handle [widget event]."
   - Visibility sync: `_sync_*_visibility` → "Show/hide [section] based on [condition]."
   - Apply side effects: `_apply_*_side_effects` → "Propagate [change] to dependent widgets."
3. Add `-> None` return type to all methods (virtually all are void).
4. Add parameter type annotations to non-callback methods.

### interaction/layout.py
1762 lines, ~9 methods, 1 docstring ("Execute build.").

1. Replace class docstring.
2. Replace "Execute build." with meaningful docstring for `build()`.
3. Document the ~8 other methods (likely: `_create_left_panel`, `_create_right_panel`,
   `_create_camera_panel`, `_create_tab_bar`, `_create_plot_area`, etc.).
4. Add return types to all methods.

### interaction/runtime.py
~916 lines with partial coverage.

1. Replace class docstring.
2. Add docstrings to all undocumented methods.
3. Add return type annotations.

### interaction/camera.py
~180 lines, no method docstrings.

1. Replace class docstring.
2. Add docstrings to all methods.
3. Add type annotations.

## Method Docstring Depth Guide

Same as Prompt 2A — refer to shared-context.md:
- DPG callbacks: one-liner stating widget/event.
- State synchronization: one-liner stating source → target.
- Widget construction: one-liner naming the section.
- Complex logic: full Args/Returns.

## Validation

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

## Deliverables

1. `interaction/__init__.py` with three-section docstring.
2. `controls.py`: ~67 methods with docstrings and return types.
3. `layout.py`: ~9 methods with meaningful docstrings.
4. `runtime.py`: All methods documented.
5. `camera.py`: All methods documented.
6. Zero placeholder docstrings remaining.

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.

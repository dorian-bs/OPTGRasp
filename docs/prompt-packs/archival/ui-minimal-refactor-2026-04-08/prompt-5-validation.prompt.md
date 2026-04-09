# Prompt 5 — Validation Sweep

> **Read first:** `shared-context.md` in this directory, then `CLAUDE.md`
> **Depends on:** Prompt 1, 2, 3, 4

## Goal

Verify that all 4 previous prompts introduced no regressions. Check tag
integrity, test results, stale references, and tooltip/debug functionality.

## Validation Steps

### Step 1: Run UI-specific tests

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

All must pass. If any fail, fix the root cause in the touched files.

### Step 2: Run full test suite

```bash
python -m pytest src/tests -q
```

All must pass (except the 4 known pre-existing failures in
`test_optimization_fitness_components.py` — do not block on these).

### Step 3: Grep for stale references

```bash
grep -rn "ui_sim_config_tab_bar\|ui_controller_tab_bar" src/ --include="*.py"
```
Expected: **zero results**. These tags should no longer exist anywhere.

```bash
grep -rn "ui_debug_tree" src/ --include="*.py"
```
Expected: **zero results** (tag was replaced by `ui_debug_window`). If found
in tests or other mixins, update the reference.

```bash
grep -rn "ui_opt_fitness_ref_tree" src/ --include="*.py"
```
Expected: **zero results** (tree node removed, content moved to tooltips).

### Step 4: Verify tag integrity for moved/new widgets

Confirm these tags exist in the codebase (grep or read layout.py):

**New tags (should exist):**
- `ui_main_tab_bar`
- `ui_debug_window`
- `ui_btn_toggle_debug`

**Preserved tags (should still exist, new parent):**
- `ui_sim_config_tab`, `ui_sim_plot_tab`, `ui_controller_tab`, `ui_optimization_tab`
- All `ui_dbg_group_*` and `ui_dbg_*_row_*` tags (now in `ui_debug_window`)

**Removed tags (should NOT exist):**
- `ui_sim_config_tab_bar`
- `ui_controller_tab_bar`
- `ui_debug_tree`
- `ui_opt_fitness_ref_tree`

### Step 5: Verify tooltip coverage

Search for remaining inline muted-color help text (should be minimal):

```bash
grep -n "color=(15[0-9], 15[0-9], 15[0-9]" src/robot_grasp/ui/dashboard/interaction/layout.py
grep -n "color=(16[0-9], 16[0-9], 16[0-9]" src/robot_grasp/ui/dashboard/interaction/layout.py
```

Remaining matches should only be:
- Camera help text (`ui_camera_help`) — intentionally kept
- Section header labels (color 180) — not help text
- Status messages — not help text

All other muted-color help text should have been converted to tooltips.

### Step 6: Verify optimization visibility sync

Check that `_sync_optimization_section_visibility()` in `optimization.py` or
`controls.py` still correctly toggles:
- `ui_opt_algorithm_ga_tree` (show when algorithm is GA)
- `ui_opt_algorithm_cma_tree` (show when algorithm is CMA-ES)
- `ui_opt_material_ranges_group` / `ui_opt_material_fixed_family_group`

These should work identically because the tags are preserved.

### Step 7: Update docs/design/ui-subsystem.md

In `docs/design/ui-subsystem.md`, update:
1. Tab description: "Settings tabs: Simulation, Plot, Manual, Optimization"
   (was: Simulation, Controller)
2. Add mention of floating debug window
3. Note that help text is now hover tooltips

### Step 8: Verify no geometry changes leaked in

```bash
grep -n "layout_geometry" src/robot_grasp/ui/dashboard/interaction/layout.py | head -20
```

Confirm `layout_geometry.py` was not modified:
```bash
git diff src/robot_grasp/ui/dashboard/helpers/layout_geometry.py
```

Expected: no changes.

## Completion Report

After all steps, confirm:

| Check | Status |
|-------|--------|
| UI tests pass | |
| Full suite passes | |
| No stale tab bar references | |
| No stale `ui_debug_tree` references | |
| No stale `ui_opt_fitness_ref_tree` references | |
| All widget tags intact | |
| Tooltips on all inline help text locations | |
| Floating debug window works (toggle + X button) | |
| Optimization visibility sync works | |
| docs/design/ui-subsystem.md updated | |
| No geometry changes | |

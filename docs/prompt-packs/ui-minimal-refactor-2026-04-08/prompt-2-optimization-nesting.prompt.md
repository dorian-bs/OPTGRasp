# Prompt 2 — Optimization Tab Nesting Cleanup

> **Read first:** `shared-context.md` in this directory, then `CLAUDE.md`, then `docs/design/ui-subsystem.md`
> **Depends on:** Prompt 1 (single tab bar must be in place)

## Goal

Reduce excessive nesting depth in the Optimization tab by promoting select
`tree_node` wrappers to `collapsing_header` or removing purely decorative
grouping levels. Keep all widgets, tags, and ordering identical.

## Current Nesting Problems

The Optimization tab has this hierarchy (worst cases marked with depth):

```
ui_optimization_tab
  Execute (collapsing_header)
    Optimizer (tree_node)                      depth 3
      GA Params (tree_node)                    depth 4
      CMA-ES Params (tree_node)               depth 4
      Fitness Tuning (tree_node)               depth 4
        Parameter Reference (tree_node)        depth 5  <- worst
      Run (tree_node)                          depth 4
        Settings (tree_node)                   depth 5
          Reset (tree_node)                    depth 6  <- worst
        Current Simulated Parameters (tree_node) depth 5
      Results (tree_node)                      depth 4
  Parameters (collapsing_header)
    Additional Settings (tree_node)            depth 3
    Sensor (tree_node)                         depth 3
      Fingertip Sensor Families (tree_node)    depth 4
    Controller (tree_node)                     depth 3
      Shared Ranges (tree_node)               depth 4
        Input Filter Ranges (tree_node)        depth 5
      PID Ranges (tree_node)                   depth 4
      MPC Ranges (tree_node)                   depth 4
    Material (tree_node)                       depth 3
      Preset Families (tree_node)              depth 4
      Object Material Presets (tree_node)      depth 4
    Scenarios (tree_node)                      depth 3
```

## Target Structure

Flatten the **Execute** section only. The **Parameters** section stays as-is
because its nesting is functional (controller ranges need to group PID/MPC
separately, material needs to group presets/ranges).

```
ui_optimization_tab
  Execute (collapsing_header) — KEEP
    [Algorithm, Population, Parallel Workers, Generations — direct children, no Optimizer wrapper]
    GA Params (tree_node) — KEEP (algorithm-specific, toggled)
    CMA-ES Params (tree_node) — KEEP (algorithm-specific, toggled)
    Fitness Tuning (collapsing_header) — PROMOTE from tree_node
      Parameter Reference (tree_node) — KEEP (reference text, rarely opened)
    Run (collapsing_header) — PROMOTE from tree_node
      Settings (tree_node) — KEEP inside Run
      Current Simulated Parameters (tree_node) — KEEP inside Run
      [status text, generation, best fitness — direct children of Run]
    Results (collapsing_header) — PROMOTE from tree_node
  Parameters (collapsing_header) — KEEP as-is, no changes
    [all children unchanged]
```

## Implementation Steps

### Step 1: Remove the "Optimizer" tree_node wrapper

In `layout.py`, the Execute section starts around line ~820:
```python
with dpg.collapsing_header(label="Execute", default_open=True):
    with dpg.tree_node(label="Optimizer", default_open=False):
        dpg.add_combo(...)  # ui_opt_algorithm
        dpg.add_input_int(...)  # ui_opt_population
        ...
```

Remove the `with dpg.tree_node(label="Optimizer", ...)` wrapper. Move the
Algorithm combo, Population, Parallel Workers, and Generations inputs to be
direct children of the "Execute" collapsing header. Keep GA Params and CMA-ES
Params tree_nodes as they are (they're algorithm-specific and conditionally
shown).

### Step 2: Promote "Fitness Tuning" from tree_node to collapsing_header

Change:
```python
with dpg.tree_node(label="Fitness Tuning", default_open=False, tag="ui_opt_fitness_tuning_tree"):
```
To:
```python
with dpg.collapsing_header(label="Fitness Tuning", default_open=False, tag="ui_opt_fitness_tuning_tree"):
```

Keep the `tag` the same. All children (weight sliders, warmup skip, parameter
reference tree) stay inside.

### Step 3: Promote "Run" from tree_node to collapsing_header

Change:
```python
with dpg.tree_node(label="Run", default_open=True):
```
To:
```python
with dpg.collapsing_header(label="Run", default_open=True, tag="ui_opt_run_section"):
```

Keep all children (Start/Stop buttons, speed slider, fidelity, settings tree,
simulated params tree, status texts).

**Note:** The original "Run" tree_node has no tag. Adding one is safe (new tag,
not renaming an existing one). If you prefer not to add a tag, that's also fine.

### Step 4: Promote "Results" from tree_node to collapsing_header

Change:
```python
with dpg.tree_node(label="Results", default_open=False):
```
To:
```python
with dpg.collapsing_header(label="Results", default_open=False, tag="ui_opt_results_section"):
```

Keep all children (best candidate combo, apply button, saved results combo,
import button).

### Step 5: Verify tag references

Grep for `ui_opt_fitness_tuning_tree` in the codebase to check if any code
references this tag for visibility toggling or other purposes. Since we kept the
tag, it should work identically whether it's a `tree_node` or a
`collapsing_header`.

Also check for any code that iterates DPG children of the Execute header, as
the nesting change could affect child lookup.

### Step 6: Run tests

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Fix any failures before proceeding.

## What NOT to Change

- **Parameters section:** Leave all tree_nodes as they are. The nesting there
  serves real grouping purposes (PID ranges vs MPC ranges, etc.)
- **Widget ordering:** Keep every widget in the same position within its section
- **Help text / inline descriptions:** Leave all `dpg.add_text()` help blocks (tooltip migration is in Prompt 3)
- **Widget widths / sizing:** No changes — the current layout is geometry-optimized
- **layout_geometry.py:** Do not touch
- **GA/CMA-ES visibility logic:** These tree_nodes are toggled by
  `_sync_optimization_section_visibility()` — preserve that behavior

## Verification Checklist

- [ ] "Optimizer" tree_node removed; its children are direct under "Execute"
- [ ] "Fitness Tuning" is now a `collapsing_header` (same tag)
- [ ] "Run" is now a `collapsing_header`
- [ ] "Results" is now a `collapsing_header`
- [ ] Parameters section is completely unchanged
- [ ] All existing DPG tags preserved
- [ ] Visibility sync for GA/CMA-ES tree_nodes still works
- [ ] UI tests pass

# Prompt 1 — Merge Dual Tab Bars + Rename Controller to Manual

> **Read first:** `shared-context.md` in this directory, then `CLAUDE.md`, then `docs/design/ui-subsystem.md`

## Goal

Replace the two stacked tab bars in the left-panel controls area with a single
tab bar containing all 4 tabs. Rename "Controller" to "Manual".

## Context

Current structure in `_build_dashboard_window()` inside `ui_controls_scroll`:

```
ui_controls_scroll
  ui_sim_config_tab_bar          <- Tab bar 1
    ui_sim_config_tab            <- "Simulation"
    ui_sim_plot_tab              <- "Plot"
  ui_controller_tab_bar          <- Tab bar 2
    ui_controller_tab            <- "Controller"
    ui_optimization_tab          <- "Optimization"
  Advanced (collapsing header)
```

Target structure:

```
ui_controls_scroll
  ui_main_tab_bar                <- Single tab bar (NEW tag)
    ui_sim_config_tab            <- "Simulation" (same tag, new parent)
    ui_sim_plot_tab              <- "Plot" (same tag, new parent)
    ui_controller_tab            <- "Manual" (same tag, label changed, new parent)
    ui_optimization_tab          <- "Optimization" (same tag, new parent)
  Advanced (collapsing header)   <- unchanged
```

## Implementation Steps

### Step 1: Find the dual tab bar pattern in layout.py

Locate lines ~269-623 which contain:
```python
with dpg.tab_bar(tag="ui_sim_config_tab_bar"):
    with dpg.tab(label="Simulation", tag="ui_sim_config_tab"):
        ...
    with dpg.tab(label="Plot", tag="ui_sim_plot_tab"):
        ...
with dpg.tab_bar(tag="ui_controller_tab_bar"):
    with dpg.tab(label="Controller", tag="ui_controller_tab"):
        ...
    with dpg.tab(label="Optimization", tag="ui_optimization_tab"):
        ...
```

### Step 2: Restructure into single tab bar

Replace the two `with dpg.tab_bar(...)` blocks with a single one:

```python
with dpg.tab_bar(tag="ui_main_tab_bar"):
    with dpg.tab(label="Simulation", tag="ui_sim_config_tab"):
        # ... all Simulation tab content, unchanged ...
    with dpg.tab(label="Plot", tag="ui_sim_plot_tab"):
        # ... all Plot tab content, unchanged ...
    with dpg.tab(label="Manual", tag="ui_controller_tab"):
        # ... all Controller tab content, unchanged (only label changed) ...
    with dpg.tab(label="Optimization", tag="ui_optimization_tab"):
        # ... all Optimization tab content, unchanged ...
```

**Critical:** All widget content inside each tab stays exactly the same. Only the
tab bar wrapper and the "Controller" label change.

### Step 3: Grep for stale references

Search the entire codebase for references to the old tab bar tags:
- `ui_sim_config_tab_bar`
- `ui_controller_tab_bar`

These tags should no longer exist. If any code references them (e.g. in
`controls.py`, `runtime.py`, `persistence.py`, tests), update those references
to `ui_main_tab_bar` or remove them if they were just checking existence.

### Step 4: Verify the "Controller" label string

Search for the string `"Controller"` in layout.py to ensure the tab label was
changed to `"Manual"`. Also check if any code uses the label text for logic
(unlikely, but verify).

### Step 5: Run tests

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Fix any failures before proceeding.

## What NOT to Change

- Widget widths, heights, or any sizing — the current layout is optimized
- `layout_geometry.py` — no responsive layout changes
- Camera panel — stays 500px with same structure
- Advanced section — stays at bottom, same content (debug extraction is in a later prompt)
- Any widget content inside tabs — only the tab bar wrapper changes

## Verification Checklist

- [ ] Single `ui_main_tab_bar` exists with 4 child tabs
- [ ] `ui_sim_config_tab_bar` removed from code
- [ ] `ui_controller_tab_bar` removed from code
- [ ] Tab labels are: Simulation, Plot, Manual, Optimization
- [ ] All widget tags inside tabs are unchanged
- [ ] No stale references to old tab bar tags
- [ ] UI tests pass

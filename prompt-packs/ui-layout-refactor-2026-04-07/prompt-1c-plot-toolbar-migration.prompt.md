---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, plots, toolbar]
decision: 1C
---

# Prompt 1C — Plot Toolbar Migration

## Prompt Text

You are executing UI layout refactor batch 1C.

Prerequisite: Prompt 1B must be complete (flat nesting, single tab bar).

Objective:
- Eliminate the "Plot" tab by migrating plot settings to a compact toolbar above
  the plot grid in the right panel.
- Move curve visibility controls to plot-level context menus or a single popover.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` and `docs/ui.md`.
- Read `src/robot_grasp/ui/dashboard/interaction/layout.py` fully.
- Read `src/robot_grasp/ui/dashboard/analysis/plotting.py` fully.
- Read `src/robot_grasp/ui/dashboard/helpers/layout_geometry.py`.

Primary scope:
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MODERATE MODIFY)
- `src/robot_grasp/ui/dashboard/analysis/plotting.py` (MODERATE MODIFY)
- `src/robot_grasp/ui/dashboard/helpers/layout_geometry.py` (MINOR MODIFY)

## Problem Analysis

The "Plot" tab contains 3 collapsing headers:
1. **View Settings**: Time window, Y padding, Full history, Show legends, Per-axis limits
2. **Overlay**: Previous run overlay toggle and pin
3. **Curves and Layout**: Per-plot curve visibility checkboxes + Plot slot assignment

This content belongs near the plots (right panel), not in the left control panel.
Currently the user must switch to the Plot tab to adjust a time window, then switch
back to Controller to tune a gain — constant tab-switching friction.

## Implementation Plan

### Step 1: Create Plot Toolbar Region

Add a compact toolbar at the top of the right panel:

```python
with dpg.child_window(tag=self.right_panel_tag, ...):
    # NEW: Plot toolbar (28px height)
    with dpg.child_window(height=28, border=False, no_scrollbar=True,
                           tag="ui_plot_toolbar"):
        with dpg.group(horizontal=True):
            dpg.add_slider_float(
                label="Window",
                default_value=self.state.plot_time_window,
                min_value=1.0, max_value=30.0,
                callback=self._set_var, user_data="plot_time_window",
                width=100, tag="ui_plot_time_window",
                format="%.0fs",
            )
            dpg.add_checkbox(
                label="Full",
                default_value=...,
                callback=self._set_var, user_data="plot_full_history",
                tag="ui_plot_full_history",
            )
            dpg.add_checkbox(
                label="Legend",
                default_value=...,
                callback=self._set_var, user_data="plot_show_legends",
                tag="ui_plot_show_legends",
            )
            dpg.add_checkbox(
                label="Prev Run",
                default_value=...,
                callback=self._toggle_previous_run_overlay,
                tag="ui_plot_prev_run_overlay",
            )
            dpg.add_button(
                label="Slots",
                callback=self._toggle_plot_slot_popup,
                width=50, tag="ui_btn_plot_slots",
            )

    # Plot rows (same as before but height reduced by toolbar)
    with dpg.group(horizontal=True):
        # ... plot slots ...
```

The toolbar contains:
- **Time Window** slider (compact, 100px)
- **Full** checkbox (full history toggle)
- **Legend** checkbox (show/hide legends)
- **Prev Run** checkbox (overlay toggle)
- **Slots** button (opens a popup for slot assignment)

### Step 2: Plot Slot Assignment Popup

Create a DPG popup window for slot assignment (triggered by "Slots" button):

```python
def _build_plot_slot_popup(self):
    with dpg.window(label="Plot Slot Assignment", modal=True, show=False,
                     tag="ui_plot_slot_popup", width=280, height=200,
                     no_resize=True, no_move=False):
        slot_items = list(self._plot_selection_items())
        for slot_idx, slot_key in enumerate(ui_defaults.PLOT_SLOT_KEYS, start=1):
            dpg.add_combo(
                slot_items,
                default_value=...,
                label=f"Slot {slot_idx}",
                callback=self._set_plot_slot_assignment,
                user_data=slot_key,
                width=180,
                tag=self.plot_slot_selector_tags.get(slot_key),
            )
        dpg.add_button(label="Close", callback=lambda: dpg.configure_item("ui_plot_slot_popup", show=False))

def _toggle_plot_slot_popup(self, sender=None, app_data=None, user_data=None):
    visible = dpg.is_item_shown("ui_plot_slot_popup")
    dpg.configure_item("ui_plot_slot_popup", show=not visible)
```

### Step 3: Relocate Per-Axis Limits

The per-axis Y-min/Y-max controls are rarely used. Move them to a "Plot Advanced"
collapsing section inside the popup or make them accessible via right-click on
each plot (if DPG supports it). If not, add a small "Y Limits" button to the
plot toolbar that opens a second modal.

Keep the tags: `ui_force_auto_ylim`, `ui_force_y_min`, `ui_force_y_max`,
`ui_adc_auto_ylim`, etc.

### Step 4: Curve Visibility

The dynamic curve checkboxes (ADC channels, torque channels, optimization evolution
parameters) create N checkboxes dynamically. These cannot fit in a toolbar.

Solution: Move curve visibility controls into each plot's legend. DearPyGui plot
legends already support clicking to toggle series visibility. Verify this is working
and remove the separate checkbox groups.

If DPG legend click-to-toggle is insufficient (some series need explicit checkbox
because they're programmatically controlled), keep a "Curves" button in the toolbar
that opens a modal with all curve checkboxes.

Keep all existing checkbox tags and dynamic group tags.

### Step 5: Remove Plot Tab

Delete the `with dpg.tab(label="Plot", tag="ui_sim_plot_tab"):` block and all its
contents. The widgets were moved to the toolbar, popup, and legend.

If any code references `ui_sim_plot_tab` (check `controls.py`, `plotting.py`,
tests), update those references or add a compatibility alias.

### Step 6: Update Layout Geometry

In `layout_geometry.py`, adjust `plot_h` to account for the toolbar (28px):
```python
plot_h = (vh - 20 - 28) / 2  # subtract toolbar height
```

### Step 7: Auto-Y Padding

Move the "Auto Y Padding" slider to the plot axis limits popup/modal. It's a
rarely-adjusted global setting that doesn't need toolbar space.

Keep tag: `ui_plot_auto_pad_ratio`.

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Verify:
- All plot tags resolve
- Plot slot assignment popup works
- Curve visibility toggles work (via legend or checkbox modal)
- Time window slider in toolbar updates plots in real time
- Overlay toggle works from toolbar
- No "Plot" tab exists in the UI
- Responsive layout still works at different viewport sizes

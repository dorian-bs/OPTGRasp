---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, tabs, camera, status-bar]
decision: 1A
---

# Prompt 1A — Tab Restructure + Collapsible Camera + Status Bar

## Prompt Text

You are executing UI layout refactor batch 1A.

Objective:
- Replace the dual stacked tab bars with a single 3-tab system.
- Make the camera panel collapsible.
- Add a persistent status bar at the bottom of the left panel.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/ui.md` fully.
- Read `src/robot_grasp/ui/dashboard/interaction/layout.py` fully (this is the main file you'll modify).
- Read `src/robot_grasp/ui/dashboard/manager.py` (tag definitions).
- Read `src/robot_grasp/ui/dashboard/helpers/layout_geometry.py` (responsive metrics).

Primary scope:
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MAJOR MODIFY)
- `src/robot_grasp/ui/dashboard/manager.py` (MINOR MODIFY — add new tags)
- `src/robot_grasp/ui/dashboard/helpers/layout_geometry.py` (MINOR MODIFY)

## Problem Analysis

### Dual Tab Bars
The current layout has two `dpg.tab_bar` elements stacked vertically:
- `ui_sim_config_tab_bar` contains tabs "Simulation" and "Plot"
- `ui_controller_tab_bar` contains tabs "Controller" and "Optimization"

This violates the standard tab metaphor. Users see two independent tab groups in one
scroll region, which causes confusion about content ownership.

### Camera Takes 500px
The camera child_window (`ui_camera_panel`) has `height=500` with a 400x400 image.
On a 900px viewport, this leaves only ~400px for the entire control scroll.

### No Always-Visible Status
Optimization status (`ui_opt_status`, `ui_opt_generation`, `ui_opt_best`) is buried
inside the Optimization tab. Users must navigate to see progress.

## Implementation Plan

### Step 1: Restructure Tabs

Replace the two tab bars with a single one. The new tab structure:

```python
with dpg.tab_bar(tag="ui_main_tab_bar"):
    with dpg.tab(label="Simulate", tag="ui_tab_simulate"):
        # Merge from: Simulation tab content
        # - Environment section (XML, Scenario, Material)
        # - Setup section (Recipes, Gravity, Noise)
        # - Sensors section
        # - Camera settings (moved from Advanced)
        # - Sensor Sign Mode (moved from Advanced)

    with dpg.tab(label="Tune", tag="ui_tab_tune"):
        # Merge from: Controller tab content
        # - Configuration (Control mode, Controller type, Sampling rate, Input filter)
        # - Manual Commands (Force, Position, Lift targets)
        # - Additional Actuators (XML controls)
        # - PID Gains
        # - MPC Params
        # - Topology Model (moved from Advanced)
        # - Profile I/O (controller profiles)

    with dpg.tab(label="Optimize", tag="ui_tab_optimize"):
        # Same as current Optimization tab (reorganized in prompt 2B)
```

**Tag preservation**: Keep ALL existing widget tags. Only change parent containers.
The old tab bar tags (`ui_sim_config_tab_bar`, `ui_controller_tab_bar`, etc.) will
no longer be created, but ALL widget tags within them are preserved.

**Important**: Keep the `ui_sim_config_tab`, `ui_controller_tab`, `ui_optimization_tab`
tags available by assigning them as aliases or to the new tab containers. If any test
or mixin references these tags, they must still resolve. Check `test_dashboard_mixin_characterization.py`
for tag references.

### Step 2: Collapsible Camera

Replace the fixed 500px camera panel with a collapsible design:

```python
# Camera toggle button + inline preview header
with dpg.group(horizontal=True):
    dpg.add_button(label="▼ Camera", callback=self._toggle_camera_panel,
                   tag="ui_btn_toggle_camera", width=100)
    dpg.add_text("", tag="ui_camera_status_text")  # shows "Paused" or sim time

# Camera content (collapsible)
with dpg.child_window(height=320, border=False, no_scrollbar=True,
                       tag=self.camera_panel_tag, show=True):
    dpg.add_image(self.tex_tag, width=300, height=300, tag=self.camera_image_tag)
    # ... camera handlers ...
    with dpg.group(horizontal=True):
        dpg.add_button(label="Pause Sim", callback=self._toggle_mode,
                       width=140, tag="ui_btn_pause")
        dpg.add_button(label="Reset Env", callback=self._trigger_reset,
                       width=140, tag="ui_btn_reset_env")
```

Add `_toggle_camera_panel` to controls.py:
```python
def _toggle_camera_panel(self, sender=None, app_data=None, user_data=None):
    visible = dpg.is_item_shown(self.camera_panel_tag)
    dpg.configure_item(self.camera_panel_tag, show=not visible)
    label = "▶ Camera" if visible else "▼ Camera"
    dpg.configure_item("ui_btn_toggle_camera", label=label)
```

Camera height reduced from 500→320 (image from 400x400→300x300). This frees ~180px
for the control scroll.

### Step 3: Status Bar

Add a fixed-height status bar at the bottom of the left panel (outside the scroll):

```python
with dpg.child_window(width=420, border=True, tag=self.left_panel_tag):
    # Camera (collapsible) ...
    # Control scroll (height=-30 to reserve space for status bar) ...
    with dpg.child_window(height=-1, ...):
        ...

    # Status bar — always visible
    with dpg.child_window(height=24, border=False, no_scrollbar=True,
                           tag="ui_status_bar"):
        with dpg.group(horizontal=True):
            dpg.add_text("Ready", tag="ui_status_bar_text", color=(150, 200, 150, 255))
```

Update the controls scroll `height` to `-28` (leaving room for the status bar).

Add `_update_status_bar()` to `runtime.py`, called in the render loop:
```python
def _update_status_bar(self):
    if self._is_optimization_running():
        gen = getattr(self, '_optimization_current_generation', 0)
        total = getattr(self, 'optimization_generations', 0)
        best = getattr(self, '_optimization_best_fitness', None)
        text = f"Opt: Gen {gen}/{total}"
        if best is not None:
            text += f" | Best: {best:.4f}"
        color = (150, 180, 255, 255)  # blue for optimization
    elif self.state.paused:
        text = "Paused"
        color = (255, 200, 100, 255)  # amber for paused
    else:
        ctrl = self.state.controller_type
        mode = self.state.control_mode
        text = f"{mode} | {ctrl}"
        color = (150, 200, 150, 255)  # green for running
    dpg.set_value("ui_status_bar_text", text)
    dpg.configure_item("ui_status_bar_text", color=color)
```

### Step 4: Update `layout_geometry.py`

Update `ResponsiveLayoutMetrics` to account for:
- Camera collapse state (height=320 or height=0)
- Status bar height (24px)
- New tab bar height calculation

### Step 5: Move Camera Settings and Sensor Sign

Move these from the "Advanced" collapsing header to their new homes:
- Camera settings (azimuth, elevation, distance, lookat) → Simulate tab, inside a
  "Camera" collapsing header near the bottom
- Sensor Sign Mode → Simulate tab, inside the "Sensors" collapsing header
- Topology Model → Tune tab, as its own "Topology" collapsing header

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_shared_state_controller_io.py -q
```

Check that:
- All existing tags are accessible via `dpg.get_item_info(tag)`
- Camera collapse toggle works
- Status bar updates during optimization and normal running
- Tab switching works correctly
- No widget creation errors in the DPG log

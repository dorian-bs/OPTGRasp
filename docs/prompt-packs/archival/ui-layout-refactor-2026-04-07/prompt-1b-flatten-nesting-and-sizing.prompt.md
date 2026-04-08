---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, nesting, sizing]
decision: 1B
---

# Prompt 1B — Flatten Nesting + Widget Standardization

## Prompt Text

You are executing UI layout refactor batch 1B.

Prerequisite: Prompt 1A must be complete (single tab bar exists).

Objective:
- Flatten all widget nesting to maximum 3 levels: tab → section → widget.
- Standardize widget widths to 3 tiers.
- Consolidate redundant Reset buttons.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` and `docs/ui.md`.
- Read `src/robot_grasp/ui/dashboard/interaction/layout.py` fully.
- Read `src/robot_grasp/ui/dashboard/interaction/controls.py` fully.
- Read `src/robot_grasp/ui/runtime/shared/defaults.py` and `constants.py`.

Primary scope:
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MAJOR MODIFY)
- `src/robot_grasp/ui/dashboard/interaction/controls.py` (MODERATE MODIFY)

## Problem Analysis

### Nesting Depth
The current layout nests up to 7 levels:
```
tab_bar > tab > collapsing_header > tree_node > tree_node > group > widget
```

Example: To reach a CMA-ES slider, the user must expand:
1. Optimization tab
2. Execute collapsing header
3. Optimizer tree node
4. Covariance-ES Params tree node
5. Then the slider

This is 5 clicks before interacting with the actual control.

### Inconsistent Widths
Widget widths vary wildly: 50, 80, 100, 120, 150, 170, 190, 195, 198, 200, 220, 260, 350.
No coherent grid.

### 8+ Reset Buttons
Too many independently labeled "Reset" buttons that are easy to confuse.

## Implementation Plan

### Step 1: Define Width Constants

Add to `layout.py` (class-level or computed in `_build_dashboard_window`):

```python
# Width tiers — computed from left panel width
_W_FULL = None    # panel_w - 2*pad (for sliders, combos)
_W_HALF = None    # (_W_FULL - 8) / 2 (for paired min/max inputs)
_W_ACTION = 80    # action buttons: Save, Load, Delete
_W_ICON = 40      # small icon buttons
```

In `_build_dashboard_window`, compute:
```python
pad = 8
self._W_FULL = 420 - 2 * pad  # 404
self._W_HALF = (self._W_FULL - 8) // 2  # 198
```

Replace ALL hardcoded `width=220`, `width=260`, `width=170`, etc. with the
appropriate tier. Use `_W_FULL` for all primary sliders and combos, `_W_HALF`
for paired inputs, `_W_ACTION` for action buttons.

### Step 2: Flatten Nesting — Simulate Tab

**Before** (Simulation tab):
```
collapsing_header "Environment"
  combo XML Map
  combo Scenario
  tree_node "Scenario Runtime Tuning"        ← REMOVE tree_node
    input End Time
    input Max Force
  tree_node "Object Material"                ← REMOVE tree_node
    combo Preset

collapsing_header "Setup"
  combo Recipe
  ...
  tree_node "Sensor Noise Components"        ← PROMOTE to collapsing_header
    checkbox + slider pairs (4x)
```

**After**:
```
collapsing_header "Environment"              ← default_open=True
  combo XML Map
  combo Scenario
  input End Time (s)                         ← inline, no tree wrapper
  input Max Force (N)                        ← inline, no tree wrapper
  combo Object Material Preset               ← inline, no tree wrapper

collapsing_header "Setup & Recipes"          ← merged name
  combo Recipe
  input Save Name
  [Save] [Load] [Delete]

collapsing_header "Noise"                    ← promoted from tree_node
  checkbox Master Enable
  checkbox + slider White Noise              ← on same line if possible
  checkbox + slider Pink Noise
  checkbox + slider Quantization
  checkbox + slider Impulse
  slider Object Pose Noise

collapsing_header "Sensors"                  ← same as before
  (contents unchanged)
```

**Tag preservation**: All widget tags stay the same. Only the parent containers change.
The `ui_scenario_runtime_tuning_tree`, `ui_grasped_object_material_rollup`, and
`ui_sensor_noise_components_rollup` tree_node tags are removed (their contents move
to the parent). If any code references these tags for show/hide, update the reference
to use the parent collapsing_header tag instead.

### Step 3: Flatten Nesting — Tune Tab

**Before** (Controller tab):
```
collapsing_header "Configuration"
  ...
  tree_node "Controller Input Filter"        ← PROMOTE to collapsing_header
    checkbox + combo + 3 sliders

collapsing_header "Manual Commands"
  4 sliders + Reset button

collapsing_header "PID Gains"
  3 sliders + Reset button

collapsing_header "MPC Params"
  6 widgets + Reset button

collapsing_header "Profile I/O"
  combo + input + 3 buttons
```

**After**:
```
collapsing_header "Commands"                 ← default_open=True
  4 sliders (Force Target, Pre-Contact, Position, Lift)
  [Reset Commands]

collapsing_header "Controller"               ← merged Configuration + type/mode
  combo Control Mode
  combo Controller Type
  slider Sampling Rate

collapsing_header "Input Filter"             ← promoted from tree_node
  checkbox Enable
  combo Method
  slider Alpha, Beta, Gamma

collapsing_header "PID Gains"
  3 sliders

collapsing_header "MPC Params"
  6 widgets

collapsing_header "Topology"                 ← moved from Advanced
  slider Proximal, Distal
  slider Balance, Cross Coupling

collapsing_header "Profile I/O"
  combo + input + 3 buttons
  [Reset All Controller Defaults]            ← single reset for all tuning
```

### Step 4: Consolidate Reset Buttons

Replace scattered per-section Reset buttons with a smaller number of clear resets:

| Old Buttons | New Consolidated Button | Location |
|-------------|------------------------|----------|
| Reset Gravity + Reset Sensor Noise + Reset Object Noise | **Reset Environment** | Simulate > Noise section footer |
| Reset (Configuration) + Reset (PID) + Reset (MPC) | **Reset All Gains** | Tune > Profile I/O section |
| Reset (Manual Commands) | **Reset Commands** | Tune > Commands section |
| Reset Speed (opt) | Keep as-is | Optimize > Run |
| Reset to Defaults (opt) | Keep as-is | Optimize > Settings |

This reduces 8+ reset buttons to 4, each with a clear label.

Add confirmation for destructive resets:
- No confirmation for single-section resets (Commands, Speed)
- Show inline warning text (red) before "Reset Environment" and "Reset All Gains"
  (these affect multiple parameters)

### Step 5: Update `controls.py` Callbacks

Add new consolidated reset methods:
```python
def _reset_environment_defaults(self, sender=None, app_data=None, user_data=None):
    """Reset gravity, all noise, and object noise to defaults."""
    self._reset_gravity_scale()
    self._reset_sensor_noise_settings()
    self._reset_object_noise_settings()

def _reset_all_controller_gains(self, sender=None, app_data=None, user_data=None):
    """Reset controller config, PID, and MPC to defaults."""
    self._reset_controller_configuration_defaults()
    self._reset_controller()
```

Update `_sync_controller_ui_visibility()` for the new layout structure.

### Step 6: Remove tree_node Wrappers

For every `tree_node` that was serving as a mere grouping wrapper (not a
disclosure widget for optional content), replace with either:
- Nothing (flatten into parent)
- A `dpg.add_separator()` + `dpg.add_text("Section Name")` for visual grouping
- A `collapsing_header` if the content should be hideable

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_shared_state_controller_io.py -q
```

Verify:
- All widget tags still resolve
- Nesting depth never exceeds 3 levels
- All sliders use `_W_FULL` width
- All paired inputs use `_W_HALF` width
- All action buttons use `_W_ACTION` width
- Reset buttons have distinct, descriptive labels

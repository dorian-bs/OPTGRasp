---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, tooltips, debug]
decision: 2C
---

# Prompt 2C — Tooltips + Debug Panel Extraction

## Prompt Text

You are executing UI layout refactor batch 2C.

Prerequisite: Prompts 1A-1C must be complete.

Objective:
- Replace all inline help text blocks with DearPyGui tooltips.
- Extract the 116-row debug panel into a separate floating window.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` and `docs/ui.md`.
- Read `src/robot_grasp/ui/dashboard/interaction/layout.py` fully.
- Read `src/robot_grasp/ui/dashboard/analysis/plotting.py` (debug panel code).
- Read `src/robot_grasp/ui/dashboard/interaction/controls.py`.

Primary scope:
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MAJOR MODIFY)
- `src/robot_grasp/ui/dashboard/analysis/plotting.py` (MODERATE MODIFY — debug panel)
- `src/robot_grasp/ui/dashboard/interaction/runtime.py` (MINOR MODIFY — debug window update)

## Problem Analysis

### Inline Help Text Overload
The layout contains 25+ instances of `dpg.add_text("...", color=(150-170,...), wrap=...)`
that serve as inline documentation. These permanently consume ~200px of vertical
space across the UI, pushing actual controls below the fold.

Examples:
- "Shift+drag: orbit | Ctrl+drag: zoom..." (camera help)
- "lpf: alpha-only smoothing. abg: bounded force+slope+curvature..." (input filter help)
- "Error Weight: Scales penalty on force-tracking error..." (8 help blocks in fitness ref)
- "faithful: best sim/controller realism; balanced/throughput..." (fidelity help)
- "Hidden process workers per batch (must divide population)." (workers help)
- "Eval Duration is auto-derived from selected scenario end-times." (eval help)
- "Enable and stack multiple noise effects for more realistic signals." (noise help)

These are useful for onboarding but create noise for regular users.

### Debug Panel DOM Weight
The debug panel renders 116 `dpg.add_text` rows across 6 groups (overview, runtime,
force_sensors, control, compatibility, offsets). These are created inside the main
dashboard window's widget tree, contributing to scroll jank and memory usage even
when collapsed.

## Implementation Plan

### Step 1: Convert Help Text to Tooltips

For each inline help text block, replace the `dpg.add_text()` with a tooltip on
the nearest relevant widget. DearPyGui tooltips use:

```python
with dpg.tooltip(parent=widget_tag):
    dpg.add_text("Help text here", wrap=300)
```

**Mapping of help text → tooltip parent**:

| Help Text | Attach To | Tag |
|-----------|-----------|-----|
| Camera controls (orbit/zoom/pan) | Camera image | `ui_camera_image` |
| Input filter description | Filter method combo | `ui_controller_input_filter_method` |
| Error Weight explanation | Error weight slider | `ui_opt_fit_error_weight` |
| Ideal/Input Similarity explanation | Similarity slider | `ui_opt_fit_ideal_input_similarity_weight` |
| Overshoot explanation | Overshoot slider | `ui_opt_fit_overshoot_weight` |
| Stability explanation | Stability slider | `ui_opt_fit_stability_weight` |
| Command Effort explanation | Effort slider | `ui_opt_fit_command_effort_weight` |
| Controller Compute explanation | Compute slider | `ui_opt_fit_controller_compute_weight` |
| Noise Quality explanation | Noise slider | `ui_opt_fit_noise_quality_weight` |
| Warmup Skip explanation | Warmup input | `ui_opt_fit_warmup_skip` |
| Fitness formula | Fitness section header | `ui_opt_fitness_tuning_tree` or new header tag |
| Fidelity description | Fidelity combo | `ui_opt_fidelity_profile` |
| Parallel workers description | Workers combo | `ui_opt_parallel_workers` |
| Eval duration auto-derive note | Generations input | `ui_opt_generations` |
| Force command mode | Control mode combo | `ui_control_mode` |
| Noise stacking description | Master noise toggle | `ui_noise_all_enabled` |
| Per-noise-type descriptions (4x) | Each noise checkbox | `ui_noise_white_enabled`, `ui_noise_pink_enabled`, etc. |
| Reset warning text | Reset button | `ui_btn_opt_reset_profile` |

**Rule**: If a help text cannot be naturally attached to a single widget, use a
small info icon button `dpg.add_button(label="?", width=20)` next to the section
header, and attach the tooltip to that button.

### Step 2: Remove the Parameter Reference Tree

The "Parameter Reference" tree node (`ui_opt_fitness_ref_tree`) contains 8 help
text blocks. After converting these to tooltips on individual sliders, delete the
entire tree node. This saves ~150px of vertical space.

### Step 3: Remove All Remaining Inline Help Text

After Step 1, search `layout.py` for any remaining `dpg.add_text` with `color=(150`
or `color=(160` or `color=(165` or `color=(170` that serves as help/description.
Remove these and verify no visual context is lost.

**Exception**: Keep section labels like "Plot Slots", "Sensor Families" etc. that
serve as visual separators. These use `color=(180, 180, 180)` and are structural,
not help text.

### Step 4: Extract Debug Panel to Floating Window

Create a separate DPG window for the debug panel:

```python
def _build_debug_window(self):
    with dpg.window(label="Debug Inspector", show=False, width=500, height=600,
                     tag="ui_debug_window", no_collapse=False):
        with dpg.tree_node(label="Overview", default_open=True, tag="ui_dbg_group_overview"):
            for i in range(10):
                dpg.add_text("", tag=f"ui_dbg_overview_row_{i:02d}")
        with dpg.tree_node(label="Runtime", default_open=False, tag="ui_dbg_group_runtime"):
            for i in range(24):
                dpg.add_text("", tag=f"ui_dbg_runtime_row_{i:02d}")
        with dpg.tree_node(label="Force + Sensors", default_open=False, tag="ui_dbg_group_force_sensors"):
            for i in range(24):
                dpg.add_text("", tag=f"ui_dbg_force_sensors_row_{i:02d}")
        with dpg.tree_node(label="Control", default_open=False, tag="ui_dbg_group_control"):
            for i in range(20):
                dpg.add_text("", tag=f"ui_dbg_control_row_{i:02d}")
        with dpg.tree_node(label="Compatibility + Plugin", default_open=False, tag="ui_dbg_group_compatibility"):
            for i in range(14):
                dpg.add_text("", tag=f"ui_dbg_compatibility_row_{i:02d}")
        with dpg.tree_node(label="Joint Offsets", default_open=False, tag="ui_dbg_group_offsets"):
            for i in range(24):
                dpg.add_text("", tag=f"ui_dbg_offsets_row_{i:02d}")
```

Call `_build_debug_window()` in `build()` after `_build_dashboard_window()`.

### Step 5: Add Debug Toggle

Add a small "Debug" button to the status bar (from prompt 1A):

```python
# In status bar:
dpg.add_button(label="Debug", callback=self._toggle_debug_window, width=50)
```

Or bind to a keyboard shortcut (Ctrl+D).

### Step 6: Remove Debug from Main Layout

Remove the `ui_debug_tree` tree node and all its children from the main dashboard
window's widget tree. The debug content now lives in `ui_debug_window`.

### Step 7: Update `_update_debug_panel()`

In `plotting.py`, the `_update_debug_panel()` method writes to the debug row tags.
No change needed — the tags are the same, just parented to a different window.

Verify that the update method is still called from the render loop in `runtime.py`.

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Verify:
- No inline help text visible in the main UI (all converted to tooltips)
- Hovering over a slider/combo shows the relevant help tooltip
- Debug window opens/closes with the toggle button
- Debug rows update correctly while the debug window is open
- Debug window can be moved and doesn't block the main UI
- All existing tags resolve
- The main dashboard scroll is noticeably shorter/more compact

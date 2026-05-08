---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, optimization, layout]
decision: 2B
---

# Prompt 2B — Optimization 3-Phase Layout

## Prompt Text

You are executing UI layout refactor batch 2B.

Prerequisite: Prompts 1A-1C must be complete.

Objective:
- Reorganize the Optimization tab from a single scrollable blob into a clear
  3-phase workflow: **Search Space → Algorithm → Run & Results**.
- Flatten excessive tree_node nesting within optimization controls.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` and `docs/ui.md`.
- Read `src/robot_grasp/ui/dashboard/interaction/layout.py` fully (optimization section).
- Read `src/robot_grasp/ui/dashboard/analysis/optimization.py` fully.
- Read `src/robot_grasp/ui/runtime/shared/defaults.py` and `constants.py`.

Primary scope:
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MODERATE MODIFY — optimization section only)
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` (MINOR MODIFY — visibility sync)

## Problem Analysis

The current Optimization tab has this structure:
```
collapsing_header "Execute"                         ← default_open
  tree_node "Optimizer"
    combo Algorithm
    input Population, Workers, Generations
    tree_node "Genetic Algorithm Params"             ← toggled by algorithm
      input Elites, slider Mutation
    tree_node "Covariance-ES Params"                 ← toggled by algorithm
      6 sliders
    tree_node "Fitness Tuning"
      7 sliders + 1 input
      tree_node "Parameter Reference"                ← 8 help text blocks
  tree_node "Run"
    Start/Stop buttons
    Speed slider, Fidelity combo
    tree_node "Settings"
      Result Name, Headless, Noisy Fitness, etc.
      tree_node "Reset"
        warning text + Reset button
    tree_node "Current Simulated Parameters"
      multiline text
    status/generation/best text
  tree_node "Results"
    Best candidate combo, Apply Best
    Saved results combo, Import Bests

collapsing_header "Parameters"                       ← default_closed
  tree_node "Additional Settings"
    3 checkboxes (coevolution, strict mode)
  tree_node "Sensor"
    tree_node "Fingertip Sensor Families"
      dynamic checkboxes
  tree_node "Controller"
    2 combos + tree_node "Shared Ranges" + tree_node "PID Ranges" + tree_node "MPC Ranges"
    fixed fallback group
  tree_node "Material"
    2 combos + tree_node "Preset Families" + ranges + fixed families
  tree_node "Scenarios"
    dynamic checkboxes

collapsing_header "Advanced"                        ← includes debug panel
```

This is 3 collapsing headers with 15+ tree nodes, some 4 levels deep. The most
frequent workflow (start an optimization) requires expanding "Execute" → "Run"
→ clicking Start. Configuring the search space requires expanding "Parameters"
→ "Controller" → "PID Ranges" → 6 paired inputs.

## Implementation Plan

### Step 1: New 3-Phase Structure

Replace the current 3 collapsing headers with a task-oriented flow:

```python
with dpg.tab(label="Optimize", tag="ui_tab_optimize"):

    # PHASE 1: Define WHAT to search
    with dpg.collapsing_header(label="1. Search Space", default_open=True,
                                tag="ui_opt_search_space_header"):

        # Coevolution toggles (moved from Parameters > Additional Settings)
        with dpg.group(horizontal=True):
            dpg.add_checkbox(label="Material", ..., tag="ui_opt_coevolve_material")
            dpg.add_checkbox(label="Controller", ..., tag="ui_opt_coevolve_controller")
            dpg.add_checkbox(label="Strict Sensors", ..., tag="ui_opt_sensor_model_strict_mode")

        # Sensor families — flat checkboxes (no tree wrapping)
        dpg.add_separator()
        dpg.add_text("Sensor Families", color=(180, 180, 180, 255))
        with dpg.group(horizontal=True):
            # dynamic sensor family checkboxes in a horizontal wrap
            ...

        # Scenarios — flat checkboxes
        dpg.add_separator()
        dpg.add_text("Scenarios", color=(180, 180, 180, 255))
        with dpg.group(horizontal=True):
            # dynamic scenario checkboxes
            ...

        # Controller search space (collapsible, but max 2 levels)
        with dpg.collapsing_header(label="Controller Ranges", default_open=False,
                                    tag="ui_opt_controller_ranges_header"):
            combo Controller Type
            combo Input Filter Method
            # Flat list of labeled range pairs:
            dpg.add_text("Sampling Rate (Hz)", color=(180,180,180))
            group(horizontal): input min, input max
            dpg.add_text("Pre-Contact Velocity", color=(180,180,180))
            group(horizontal): input min, input max
            # ... PID ranges (Kp, Ki, Kd) ...
            # ... MPC ranges (Q, R, Lf, Ld, Horizon) ...
            # ... Filter ranges (Alpha, Beta, Gamma) ...

        # Material search space (collapsible)
        with dpg.collapsing_header(label="Material Ranges", default_open=False,
                                    tag="ui_opt_material_ranges_header"):
            combo Body Backend
            combo Mode
            # Presets, ranges, fixed family — flat
            ...

    # PHASE 2: Configure HOW to search
    with dpg.collapsing_header(label="2. Algorithm", default_open=False,
                                tag="ui_opt_algorithm_header"):
        combo Algorithm
        input Population, Workers, Generations

        # GA params (toggled by algorithm)
        with dpg.group(tag="ui_opt_algorithm_ga_tree", show=...):
            input Elites
            slider Mutation Std

        # CMA-ES params (toggled by algorithm)
        with dpg.group(tag="ui_opt_algorithm_cma_tree", show=...):
            6 sliders (Elite Frac, Step Scale, Mean LR, Cov LR, Cov Reg, Cat Mut)

        # Fitness weights
        dpg.add_separator()
        dpg.add_text("Fitness Weights", color=(180,180,180))
        7 sliders + warmup skip input
        # Reference text moved to tooltips (prompt 2C)

    # PHASE 3: Execute and analyze
    with dpg.collapsing_header(label="3. Run & Results", default_open=True,
                                tag="ui_opt_run_results_header"):
        with dpg.group(horizontal=True):
            button Start, button Stop
        slider Speed
        combo Fidelity
        input Result Name
        checkbox Headless
        checkbox Use Noisy Fitness

        dpg.add_separator()
        dpg.add_text("Status", color=(180,180,180))
        text ui_opt_status
        text ui_opt_generation
        text ui_opt_best

        dpg.add_separator()
        dpg.add_text("Results", color=(180,180,180))
        combo Best Candidate
        button Apply Best
        combo Saved Results
        button Import Bests

        # Reset (tucked at the bottom)
        dpg.add_separator()
        button Reset to Defaults
```

### Step 2: Flatten Algorithm-Specific Params

The GA and CMA-ES parameter groups are currently tree_nodes. Change them to simple
`dpg.group` containers that are toggled via `show=True/False`:

```python
# Replace:
with dpg.tree_node(label="Genetic Algorithm Params", tag="ui_opt_algorithm_ga_tree"):
# With:
with dpg.group(tag="ui_opt_algorithm_ga_tree", show=is_ga):
    dpg.add_text("Genetic Algorithm", color=(180, 180, 180, 255))
```

Keep the same tags. The `_sync_optimization_section_visibility()` method already
uses `dpg.configure_item(tag, show=...)`, so this is compatible.

### Step 3: Flatten Controller/Material Ranges

Remove the nested tree_nodes for "Shared Ranges", "PID Ranges", "MPC Ranges"
within the controller section. Instead, present them as a flat labeled list
inside a single "Controller Ranges" collapsing_header.

Each range pair gets a label line + horizontal group:
```python
dpg.add_text("Kp | (min, max)", color=(180, 180, 180, 255))
with dpg.group(horizontal=True):
    dpg.add_input_float(tag="ui_opt_pid_kp_min", ...)
    dpg.add_input_float(tag="ui_opt_pid_kp_max", ...)
```

### Step 4: Update Visibility Sync

In `optimization.py`, update `_sync_optimization_section_visibility()` to work
with the new parent tags. The logic stays the same — only the target group tags
change if any tree_node was replaced by a group.

### Step 5: Move "Advanced" Content

The optimization "Advanced" section contained:
- Current Run Parameters text → Move to "3. Run & Results" as a collapsible group
- Smooth Evolution Plot / Star History → Move to the plot toolbar (already handled in 1C)
- Debug panel → Moved to modal (prompt 2C)
- Sensor Sign / Topology → Moved in prompt 1A

Remove the "Advanced" collapsing header entirely.

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_runtime_speed_scale.py -q
```

Verify:
- Search Space section shows/hides controller/material ranges based on coevolution toggles
- Algorithm section shows/hides GA/CMA params based on algorithm combo
- Start/Stop buttons are visible without expanding any tree nodes
- Status text updates correctly
- All optimization tags resolve
- Current optimization workflow (Start → watch → Apply Best) requires at most 2 clicks

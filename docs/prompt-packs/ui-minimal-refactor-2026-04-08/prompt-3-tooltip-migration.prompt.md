# Prompt 3 — Tooltip Migration (Inline Help Text to Hover Info)

> **Read first:** `shared-context.md` in this directory, then `CLAUDE.md`, then `docs/design/ui-subsystem.md`
> **Depends on:** Prompt 1, Prompt 2

## Goal

Convert all inline muted-color help text blocks to DPG tooltips on their
nearest parent widget, so information is available on hover instead of always
consuming vertical space.

## Pattern

**Before (inline text):**
```python
dpg.add_slider_float(label="White Scale", ..., tag="ui_noise_white_scale")
dpg.add_text("Gaussian white noise...", color=(150, 150, 150, 255), wrap=compact_slider_w)
```

**After (tooltip):**
```python
dpg.add_slider_float(label="White Scale", ..., tag="ui_noise_white_scale")
with dpg.tooltip(parent="ui_noise_white_scale"):
    dpg.add_text("Gaussian white noise...", wrap=300)
```

The tooltip parent must be the **widget tag** of the control the help text
describes. If the widget has no tag, the text describes a section header — attach
the tooltip to the nearest collapsing_header or tree_node.

## Inventory of Help Text to Convert

All are `dpg.add_text(...)` calls with `color=(150-170, 150-170, 150-170, 255)`.

### Simulation Tab — Setup Section

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~372 | "Enable and stack multiple noise effects..." | `ui_sensor_noise_components_rollup` |
| ~381 | SENSOR_NOISE_COMPONENT_DESCRIPTIONS["white"] | `ui_noise_white_enabled` |
| ~401 | SENSOR_NOISE_COMPONENT_DESCRIPTIONS["pink"] | `ui_noise_pink_enabled` |
| ~421 | SENSOR_NOISE_COMPONENT_DESCRIPTIONS["quantization"] | `ui_noise_quantization_enabled` |
| ~441 | SENSOR_NOISE_COMPONENT_DESCRIPTIONS["impulse"] | `ui_noise_impulse_enabled` |

### Simulation Tab — Sensor Section

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~489-491 | "No MuJoCo sensors found..." | `self.sensor_empty_text_tag` — **SKIP** (status text, not help) |

### Plot Tab — View Settings

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~498-499 | "Tune timeline and axis scaling..." | `ui_plot_view_settings_section` |

### Manual Tab — Configuration

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~631-632 | "Force Command Mode: ... (canonical)" | `ui_control_mode` |
| ~697-701 | "lpf: alpha-only smoothing. abg:..." | `ui_controller_input_filter_group` |

### Optimization Tab — Execute Section

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~875-878 | "Hidden process workers per batch..." | `ui_opt_parallel_workers` |
| ~890-893 | "Eval Duration is auto-derived..." | `ui_opt_generations` |
| ~1176-1179 | "faithful: best sim/controller realism..." | `ui_opt_fidelity_profile` |

### Optimization Tab — Fitness Reference (SPECIAL)

The `ui_opt_fitness_ref_tree` tree_node (lines ~1075-1123) contains 8 text
blocks describing each fitness weight slider plus the fitness formula. Instead
of keeping the tree_node:

1. **Remove** the `Parameter Reference` tree_node entirely
2. **Attach** each description as a tooltip on the corresponding fitness weight
   slider:

| Description text (prefix) | Tooltip Parent |
|---------------------------|----------------|
| "Error Weight: Scales penalty..." | `ui_opt_fit_error_weight` |
| "Ideal/Input Similarity Weight..." | `ui_opt_fit_ideal_input_weight` |
| "Overshoot Weight: Penalizes..." | `ui_opt_fit_overshoot_weight` |
| "Stability Weight: Penalizes..." | `ui_opt_fit_stability_weight` |
| "Command Effort Weight: Penalizes..." | `ui_opt_fit_effort_weight` |
| "Controller Compute Weight..." | `ui_opt_fit_compute_weight` |
| "Noise Quality Weight: Penalizes..." | `ui_opt_fit_noise_weight` |
| "Warmup Skip (s): Fixed duration..." | `ui_opt_fit_warmup_skip` |
| "Fitness formula: -(error_w*..." | `ui_opt_fitness_tuning_tree` (attach to section header) |

### Optimization Tab — Parameters Section

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~1405 | "Controller coevolution disabled..." | `ui_opt_controller_fixed_group` |

### Advanced — Debug Panel

| Line | Text (prefix) | Tooltip Parent |
|------|--------------|----------------|
| ~1634 | "Live diagnostics are throttled..." | `ui_debug_tree` — **SKIP for now** (will be in floating window, Prompt 4) |

## Implementation Steps

### Step 1: Identify each help text `dpg.add_text(...)` call

Search for `color=(15` and `color=(16` and `color=(17` in `layout.py` to find
all muted-color text items. Cross-reference with the inventory above.

### Step 2: For each help text, replace with tooltip

For each entry in the inventory:
1. **Delete** the `dpg.add_text(...)` line(s)
2. **Add** a `with dpg.tooltip(parent=<TAG>):` block after the parent widget,
   with a single `dpg.add_text(...)` child using `wrap=300`
3. Do **not** set a color on tooltip text — let it use default (white)

### Step 3: Remove the Parameter Reference tree_node

Delete the entire `with dpg.tree_node(label="Parameter Reference", ...)` block
(lines ~1075-1123). Its contents are now individual tooltips on sliders.

Verify `ui_opt_fitness_ref_tree` is not referenced elsewhere:
```bash
grep -rn "ui_opt_fitness_ref_tree" src/ --include="*.py"
```

If referenced only in layout.py, safe to remove.

### Step 4: Camera help text — KEEP as-is

The camera help text at line ~248 (`ui_camera_help`) is a keyboard shortcut
reference below the camera image. This is **not** a tooltip candidate — users
need to see it without hovering. Keep it.

### Step 5: Section header labels — KEEP as-is

Labels like "Noise Injection" (line ~364, `color=(180, 180, 180, 255)`) are
section sub-headers, not help text. Keep these.

### Step 6: Run tests

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Fix any failures before proceeding.

## What NOT to Change

- Widget widths, heights, or any sizing
- `layout_geometry.py`
- Camera help text (`ui_camera_help`)
- Section header labels (180, 180, 180 color)
- Status messages (like "No MuJoCo sensors found")
- Debug panel help text (handled in Prompt 4)

## Verification Checklist

- [ ] All ~25 inline help text blocks replaced with tooltips (except exclusions)
- [ ] `ui_opt_fitness_ref_tree` removed
- [ ] Per-slider tooltips added for all 8 fitness parameters
- [ ] Fitness formula tooltip on `ui_opt_fitness_tuning_tree`
- [ ] Camera help text preserved
- [ ] Section header labels preserved
- [ ] No widget tags renamed or removed
- [ ] UI tests pass

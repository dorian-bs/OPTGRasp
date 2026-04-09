# Prompt 3 — Validation Sweep

> **Read first:** `shared-context.md` in this directory, then `CLAUDE.md`
> **Depends on:** Prompt 1, Prompt 2

## Goal

Verify that the refactor introduced no regressions. Check tag integrity, test
results, and stale references.

## Validation Steps

### Step 1: Run UI-specific tests

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

All must pass. If any fail, fix the root cause in `layout.py` (likely a parent
reference or tag issue).

### Step 2: Run full test suite

```bash
python -m pytest src/tests -q
```

All must pass (except the 4 known pre-existing failures in
`test_optimization_fitness_components.py` — do not block on these).

### Step 3: Grep for stale tab bar references

```bash
grep -rn "ui_sim_config_tab_bar\|ui_controller_tab_bar" src/ --include="*.py"
```

Expected: **zero results**. These tags should no longer exist anywhere.

If found in test files, update them to reference `ui_main_tab_bar` or remove
the assertions.

### Step 4: Verify tag integrity for moved widgets

For each of these tags, confirm they still exist in `layout.py` and haven't been
accidentally deleted:

**Simulation tab (unchanged):**
- `ui_sim_config_tab`, `ui_environment_rollup`, `ui_xml_file`,
  `ui_scenario_combo`, `ui_scenario_runtime_tuning_tree`,
  `ui_env_setup_sim_section`, `ui_setup_recipe_combo`,
  `ui_sensor_models_section`

**Plot tab (unchanged):**
- `ui_sim_plot_tab`, `ui_plot_view_settings_section`,
  `ui_plot_time_window`, `ui_plot_full_history`,
  `ui_plot_show_legends`, `ui_env_plotted_curves_section`

**Manual tab (was Controller):**
- `ui_controller_tab`, `ui_control_mode`, `ui_controller_type`,
  `ui_target_force`, `ui_pid_group`, `ui_mpc_group`,
  `ui_config_combo`

**Optimization tab:**
- `ui_optimization_tab`, `ui_opt_algorithm`, `ui_opt_population`,
  `ui_opt_parallel_workers`, `ui_opt_generations`,
  `ui_opt_algorithm_ga_tree`, `ui_opt_algorithm_cma_tree`,
  `ui_opt_fitness_tuning_tree`, `ui_btn_opt_start`, `ui_btn_opt_stop`,
  `ui_opt_speed_scale`, `ui_opt_fidelity_profile`, `ui_opt_status`,
  `ui_opt_best_candidate_combo`, `ui_opt_saved_result_combo`,
  `ui_opt_coevolve_material`, `ui_opt_coevolve_controller`

**Advanced section (unchanged):**
- `ui_debug_tree`, `ui_sensor_sign_mode`, `ui_topology_prox`,
  `ui_camera_mode`

### Step 5: Verify optimization visibility sync

Check that `_sync_optimization_section_visibility()` in `optimization.py` or
`controls.py` still correctly toggles:
- `ui_opt_algorithm_ga_tree` (show when algorithm is GA)
- `ui_opt_algorithm_cma_tree` (show when algorithm is CMA-ES)
- `ui_opt_material_ranges_group` / `ui_opt_material_fixed_family_group` etc.

These should work identically because the tags are preserved and the parent
change (tree_node -> collapsing_header for some) doesn't affect `dpg.show_item`
/ `dpg.hide_item`.

### Step 6: Update docs/design/ui-subsystem.md (if needed)

In `docs/design/ui-subsystem.md`, the Controls mixin description says:
> "Settings tabs: Simulation, Controller, Optimization, Advanced"

Update to:
> "Settings tabs: Simulation, Plot, Manual, Optimization, Advanced"

(This reflects the single tab bar with all 4 tabs.)

## Completion Report

After all steps, confirm:

| Check | Status |
|-------|--------|
| UI tests pass | |
| Full suite passes | |
| No stale tab bar references | |
| All widget tags intact | |
| Optimization visibility sync works | |
| docs/design/ui-subsystem.md updated | |

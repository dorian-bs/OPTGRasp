---
type: shared-context
status: active
updated: 2026-04-07
tags: [ui, refactor, dearpygui, shared]
---

# Shared Context — UI Layout Refactor

Every prompt in this pack MUST read this file first.

## Mandatory Pre-reads

Before making any changes, read these files:
1. `CLAUDE.md` — project invariants
2. `docs/ui.md` — UI subsystem architecture, DPG tag contract, mixin structure

## DPG Tag Contract (CRITICAL)

DearPyGui item tags are **API contracts**. Renaming or removing a tag breaks:
- Persistence schemas (saved profiles reference tags by name)
- Cross-mixin references (plotting reads layout tags)
- Test assertions (`test_dashboard_mixin_characterization.py`)

**Rules**:
- NEVER rename an existing tag. You may add new tags.
- When moving a widget to a new parent, keep the same tag.
- When replacing a widget, delete the old one and create a new one with the same tag.
- Use `dpg.move_item()` or delete+recreate — never rename.

## Tag Inventory (Do Not Rename)

### Layout Structure Tags
```
ui_dashboard_window, ui_left_panel, ui_right_panel, ui_camera_panel,
ui_camera_image, ui_camera_help, ui_camera_handlers, ui_controls_scroll,
ui_btn_pause, ui_btn_reset_env, mujoco_render_texture
```

### Tab Tags
```
ui_sim_config_tab_bar, ui_sim_config_tab, ui_sim_plot_tab,
ui_controller_tab_bar, ui_controller_tab, ui_optimization_tab
```

### Simulation Section Tags
```
ui_environment_rollup, ui_xml_file, ui_scenario_combo,
ui_scenario_runtime_tuning_tree, ui_scenario_end_time_s, ui_scenario_max_force_n,
ui_grasped_object_material_rollup, ui_grasped_object_material_preset,
ui_env_setup_sim_section, ui_setup_recipe_combo, ui_setup_recipe_name,
ui_gravity_scale, ui_noise_all_enabled, ui_sensor_noise_components_rollup,
ui_noise_white_enabled, ui_noise_white_scale, ui_noise_pink_enabled,
ui_noise_pink_scale, ui_noise_quantization_enabled, ui_noise_quantization_scale,
ui_noise_impulse_enabled, ui_noise_impulse_scale, ui_object_noise_scale,
ui_sensor_models_section, ui_chk_remove_sensor_saturation,
ui_sensor_sync_all_tips, ui_sensor_control_group, ui_sensor_control_empty
```

### Plot Tags
```
ui_plot_time_window, ui_plot_auto_pad_ratio, ui_plot_full_history,
ui_plot_show_legends, ui_plot_axis_limits_tree, ui_plot_view_settings_section,
ui_plot_overlay_section, ui_plot_prev_run_overlay, ui_pin_previous_run_mode,
ui_btn_pin_prev_run, ui_env_plotted_curves_section,
ui_plot_slot_1, ui_plot_slot_2, ui_plot_slot_3, ui_plot_slot_4,
ui_plot_slot_select_1, ui_plot_slot_select_2, ui_plot_slot_select_3, ui_plot_slot_select_4,
ui_plot_staging, plot_force_tracking, plot_adc, plot_torque, plot_diag,
plot_force_location, plot_optimization, plot_optimization_evolution, plot_optimization_star
```

### Controller Tags
```
ui_control_mode, ui_controller_type, ui_controller_sampling_rate_hz,
ui_controller_input_filter_group, ui_controller_input_filter_enabled,
ui_controller_input_filter_method, ui_controller_input_filter_alpha,
ui_controller_input_filter_beta, ui_controller_input_filter_gamma,
ui_target_force, ui_pre_contact_velocity_scale, ui_position_target,
ui_lift_target, ui_xml_control_section, ui_xml_control_empty, ui_xml_control_group,
ui_pid_group, ui_pid_kp, ui_pid_ki, ui_pid_kd,
ui_mpc_group, ui_mpc_q, ui_mpc_r, ui_mpc_lf, ui_mpc_ld, ui_mpc_ld_exact,
ui_mpc_horizon, ui_config_combo, ui_save_name
```

### Optimization Tags
```
ui_opt_algorithm, ui_opt_population, ui_opt_parallel_workers, ui_opt_generations,
ui_opt_algorithm_ga_tree, ui_opt_elites, ui_opt_mutation,
ui_opt_algorithm_cma_tree, ui_opt_cma_elite_frac, ui_opt_cma_step_scale,
ui_opt_cma_mean_lr, ui_opt_cma_cov_lr, ui_opt_cma_cov_reg, ui_opt_cma_category_mut_prob,
ui_opt_fitness_tuning_tree, ui_opt_fit_error_weight,
ui_opt_fit_ideal_input_similarity_weight, ui_opt_fit_overshoot_weight,
ui_opt_fit_stability_weight, ui_opt_fit_command_effort_weight,
ui_opt_fit_controller_compute_weight, ui_opt_fit_noise_quality_weight,
ui_opt_fit_warmup_skip, ui_opt_fitness_ref_tree,
ui_btn_opt_start, ui_btn_opt_stop, ui_opt_speed_scale, ui_btn_opt_reset_speed,
ui_opt_fidelity_profile, ui_opt_result_name, ui_opt_run_headless,
ui_opt_use_noisy_measurement, ui_opt_evo_moving_avg, ui_opt_star_history_count,
ui_btn_opt_reset_profile, ui_opt_current_sim_params,
ui_opt_status, ui_opt_generation, ui_opt_best,
ui_opt_best_candidate_combo, ui_btn_opt_apply_best,
ui_opt_saved_result_combo, ui_btn_opt_import_saved,
ui_opt_coevolve_material, ui_opt_coevolve_controller,
ui_opt_sensor_model_strict_mode, ui_opt_controller_types,
ui_opt_input_filter_methods, ui_opt_material_backend_body,
ui_opt_material_mode, ui_opt_material_presets_tree,
ui_opt_material_presets_group, ui_opt_object_material_presets_tree,
ui_opt_object_material_presets_group, ui_opt_material_fixed_family_group,
ui_opt_material_fixed_family, ui_opt_material_ranges_group,
ui_opt_material_fixed_cont_group,
ui_opt_controller_shared_group, ui_opt_controller_pid_group,
ui_opt_controller_mpc_group, ui_opt_controller_fixed_group
```

### Advanced / Debug / Camera Tags
```
ui_sensor_sign_mode, ui_topology_prox, ui_topology_dist,
ui_topology_bal, ui_topology_cross,
ui_camera_mode, ui_camera_azimuth, ui_camera_elevation,
ui_camera_distance, ui_camera_lookat_x, ui_camera_lookat_y, ui_camera_lookat_z,
ui_debug_tree, ui_dbg_group_overview, ui_dbg_group_runtime,
ui_dbg_group_force_sensors, ui_dbg_group_control,
ui_dbg_group_compatibility, ui_dbg_group_offsets
```

## File Ownership

| File | Primary Mixin | What It Does |
|------|--------------|--------------|
| `layout.py` | UILayoutMixin | ALL widget creation — `build()` entry point |
| `controls.py` | UIControlsMixin | Callbacks, state sync, visibility |
| `optimization.py` | UIOptimizationMixin | Optimization loop, param UI, result management |
| `plotting.py` | UIPlottingMixin | Plot series, curve visibility, debug panel |
| `persistence.py` | UIPersistenceMixin | Save/load/delete profiles and recipes |
| `runtime.py` | UIRuntimeMixin | Render loop, XML discovery, sample drain |
| `camera.py` | UICameraMixin | Mouse/keyboard camera interaction |
| `manager.py` | UIManager | 7-mixin composition, tag definitions |

## Callback Flow

```
Widget callback → _set_var(sender, app_data, user_data)
  → _normalize_callback_value()
  → lock(SharedState) → write field
  → _apply_var_side_effects(field_name)
    → may trigger _request_full_env_reset()
    → may trigger _sync_controller_ui_visibility()
    → may trigger _sync_sensor_config_controls()
```

Optimization widgets use `_set_optimization_param()` instead of `_set_var()`.

## Test Commands

After any layout change, run:
```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_shared_state_controller_io.py -q
```

After all prompts, run full:
```bash
python -m pytest src/tests -q
```

## Non-Negotiable Constraints

1. Do NOT call DPG APIs from worker threads.
2. Lock all cross-thread SharedState mutations.
3. Preserve ALL existing DPG tags (treat as API contracts).
4. Callback side-effects must remain deterministic and bounded.
5. Reset-sensitive changes must still trigger `_request_full_env_reset`.
6. Do NOT use `print()` — use `log_event()` from `robot_grasp.config.runtime_logging`.

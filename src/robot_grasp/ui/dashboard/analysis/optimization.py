"""DPG-dependent optimization dashboard controls and visualization.

Role in runtime architecture:
    Provide DearPyGui widget synchronization and UI callbacks for the optimization
    panel. Inherits non-DPG logic from OrchestrationMixin and HeadlessMixin.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.orchestration.OptimizationOrchestrationMixin`
    - `robot_grasp.ui.dashboard.analysis.headless.OptimizationHeadlessMixin`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

from __future__ import annotations

import threading

import dearpygui.dearpygui as dpg
import numpy as np

from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.dashboard.analysis.headless import OptimizationHeadlessMixin
from robot_grasp.ui.dashboard.analysis.orchestration import OptimizationOrchestrationMixin
from robot_grasp.ui.dashboard.helpers.normalization import (
    clamp_float,
    clamp_int,
    normalize_range_pair,
)


class UIOptimizationMixin(OptimizationOrchestrationMixin, OptimizationHeadlessMixin):
    """Provide CMA-ES and GA optimization controls and fitness visualization for the dashboard.

    Manage optimization lifecycle including start, stop, and parameter configuration.
    Coordinate headless and in-process optimization runs, candidate evaluation, and
    result persistence. Visualize fitness evolution and best-candidate selection.
    """

    def _sync_optimization_current_run_params_ui(self):
        advanced_text = self._optimization_current_run_params_text()

        if dpg.does_item_exist("ui_opt_current_run_params_advanced"):
            dpg.set_value("ui_opt_current_run_params_advanced", advanced_text)

    def _reset_optimization_speed_scale(self, sender=None, app_data=None, user_data=None):
        _ = sender
        _ = app_data
        _ = user_data
        self.optimization_runtime_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
        if dpg.does_item_exist("ui_opt_speed_scale"):
            dpg.set_value("ui_opt_speed_scale", float(self.optimization_runtime_speed_scale))
        with self.state.lock:
            self.state.optimization_speed_scale = float(self.optimization_runtime_speed_scale)
        self._save_optimization_preferences()

    def _set_optimization_range_pair_param(self, field, app_data, sync_ui):
        specs = self._optimization_range_pair_specs()
        if field not in specs:
            return False

        spec = dict(specs[field])
        if bool(spec.get("as_int", False)):
            lo_i, hi_i = normalize_range_pair(
                app_data,
                hard_lo=float(spec["hard_lo"]),
                hard_hi=float(spec["hard_hi"]),
                fallback_lo=float(getattr(self, spec["min_field"], spec["hard_lo"])),
                fallback_hi=float(getattr(self, spec["max_field"], spec["hard_hi"])),
                as_int=True,
            )
            setattr(self, spec["min_field"], lo_i)
            setattr(self, spec["max_field"], hi_i)
            if sync_ui and dpg.does_item_exist(spec["min_tag"]):
                dpg.set_value(spec["min_tag"], int(lo_i))
            if sync_ui and dpg.does_item_exist(spec["max_tag"]):
                dpg.set_value(spec["max_tag"], int(hi_i))
            if sync_ui and dpg.does_item_exist(spec["range_tag"]):
                dpg.set_value(spec["range_tag"], [int(lo_i), int(hi_i)])
        else:
            lo_f, hi_f = normalize_range_pair(
                app_data,
                hard_lo=float(spec["hard_lo"]),
                hard_hi=float(spec["hard_hi"]),
                fallback_lo=float(getattr(self, spec["min_field"], spec["hard_lo"])),
                fallback_hi=float(getattr(self, spec["max_field"], spec["hard_hi"])),
                as_int=False,
            )
            setattr(self, spec["min_field"], lo_f)
            setattr(self, spec["max_field"], hi_f)
            if sync_ui and dpg.does_item_exist(spec["min_tag"]):
                dpg.set_value(spec["min_tag"], float(lo_f))
            if sync_ui and dpg.does_item_exist(spec["max_tag"]):
                dpg.set_value(spec["max_tag"], float(hi_f))
            if sync_ui and dpg.does_item_exist(spec["range_tag"]):
                dpg.set_value(spec["range_tag"], [float(lo_f), float(hi_f)])

        self._save_optimization_preferences()
        return True

    def _set_optimization_text_param(self, field, app_data, sync_ui):
        text_fields = {
            "optimization_sensor_groups_text",
            "optimization_sensor_families_text",
            "optimization_scenarios_text",
            "optimization_result_name",
            "optimization_material_mode",
            "optimization_material_backend_body_type",
            "optimization_material_presets_text",
            "optimization_object_material_presets_text",
            "optimization_material_fixed_family",
            "optimization_controller_types_text",
            "optimization_input_filter_methods_text",
            "optimization_controller_genes_text",
            "optimization_algorithm",
            "optimization_fidelity_profile",
        }
        if field not in text_fields:
            return False

        setattr(self, field, str(app_data or "").strip())

        if field == "optimization_input_filter_methods_text":
            selected_methods = self._selected_input_filter_methods(getattr(self, "optimization_input_filter_methods_text", ""))
            self.optimization_input_filter_methods_text = ", ".join(selected_methods)
            if sync_ui and dpg.does_item_exist("ui_opt_input_filter_methods"):
                dpg.set_value("ui_opt_input_filter_methods", str((selected_methods or [getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")])[0]))

        if field == "optimization_material_backend_body_type":
            self.optimization_material_backend_body_type = self._selected_optimization_material_body_type()
            if sync_ui:
                self._sync_optimization_material_profile_controls()

        if field == "optimization_algorithm":
            self.optimization_algorithm = self._selected_optimization_algorithm(getattr(self, "optimization_algorithm", ""))
            if sync_ui and dpg.does_item_exist("ui_opt_algorithm"):
                dpg.set_value("ui_opt_algorithm", self.optimization_algorithm)
            if sync_ui:
                self._sync_optimization_section_visibility()

        if field == "optimization_fidelity_profile":
            self.optimization_fidelity_profile = str(
                ui_defaults.canonical_optimization_fidelity_profile(
                    getattr(self, "optimization_fidelity_profile", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful"))
                )
            )
            if sync_ui and dpg.does_item_exist("ui_opt_fidelity_profile"):
                dpg.set_value("ui_opt_fidelity_profile", self.optimization_fidelity_profile)
            with self.state.lock:
                self.state.optimization_fidelity_profile = str(self.optimization_fidelity_profile)

        if field in {"optimization_material_mode", "optimization_controller_types_text"} and sync_ui:
            self._sync_optimization_section_visibility()

        if field in {"optimization_controller_types_text", "optimization_input_filter_methods_text"} and sync_ui:
            self._sync_optimization_evolution_plot_series()

        self._save_optimization_preferences()
        return True

    def _sync_optimization_parallel_workers_ui(self):
        pop_size = int(
            getattr(
                self,
                "optimization_pop_size",
                ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE,
            )
        )
        valid_values = self._optimization_parallel_worker_factors(pop_size)
        current = self._normalize_optimization_parallel_workers(
            getattr(
                self,
                "optimization_parallel_workers",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1),
            ),
            pop_size,
        )
        self.optimization_parallel_workers = int(current)
        if dpg.does_item_exist("ui_opt_parallel_workers"):
            dpg.configure_item(
                "ui_opt_parallel_workers",
                items=[str(v) for v in valid_values],
            )
            dpg.set_value("ui_opt_parallel_workers", str(current))

    def _set_optimization_int_param(self, field, app_data, sync_ui):
        int_fields = {
            "optimization_pop_size",
            "optimization_parallel_workers",
            "optimization_generations",
            "optimization_elite_count",
            "optimization_mpc_horizon_min",
            "optimization_mpc_horizon_max",
            "optimization_star_history_count",
        }
        if field not in int_fields:
            return False

        pop_size = int(
            getattr(
                self,
                "optimization_pop_size",
                ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE,
            )
        )
        value = int(getattr(self, field, 0))
        if field == "optimization_pop_size":
            value = clamp_int(app_data, ui_defaults.OPTIMIZATION_POPULATION_SIZE_MIN, ui_defaults.OPTIMIZATION_POPULATION_SIZE_MAX, value)
            pop_size = int(value)
        elif field == "optimization_parallel_workers":
            value = self._normalize_optimization_parallel_workers(app_data, pop_size)
        elif field == "optimization_generations":
            value = clamp_int(app_data, ui_defaults.OPTIMIZATION_GENERATIONS_MIN, ui_defaults.OPTIMIZATION_GENERATIONS_MAX, value)
        elif field == "optimization_star_history_count":
            value = clamp_int(
                app_data,
                int(getattr(ui_defaults, "OPTIMIZATION_STAR_HISTORY_COUNT_MIN", 1)),
                int(getattr(ui_defaults, "OPTIMIZATION_STAR_HISTORY_COUNT_MAX", 20)),
                int(getattr(self, "optimization_star_history_count", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_STAR_HISTORY_COUNT", 5))),
            )
        elif field == "optimization_mpc_horizon_min":
            value = clamp_int(
                app_data,
                int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
                value,
            )
        elif field == "optimization_mpc_horizon_max":
            value = clamp_int(
                app_data,
                int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
                value,
            )
        else:
            pop_size = int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))
            value = clamp_int(
                app_data,
                ui_defaults.OPTIMIZATION_ELITE_COUNT_MIN,
                max(ui_defaults.OPTIMIZATION_ELITE_COUNT_MIN, pop_size),
                value,
            )

        setattr(self, field, value)

        if field == "optimization_pop_size" and bool(getattr(self, "optimization_evolution_use_moving_average", False)) and sync_ui:
            self._sync_optimization_evolution_plot_series()
        if field == "optimization_star_history_count" and sync_ui:
            if dpg.does_item_exist("ui_opt_star_history_count"):
                dpg.set_value("ui_opt_star_history_count", int(value))
            self._sync_optimization_star_plot_series()
        if field == "optimization_pop_size":
            self.optimization_parallel_workers = self._normalize_optimization_parallel_workers(
                getattr(
                    self,
                    "optimization_parallel_workers",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1),
                ),
                pop_size,
            )
            if sync_ui:
                self._sync_optimization_parallel_workers_ui()
        if field == "optimization_parallel_workers" and sync_ui and dpg.does_item_exist("ui_opt_parallel_workers"):
            dpg.set_value("ui_opt_parallel_workers", str(int(value)))
        if field in {"optimization_mpc_horizon_min", "optimization_mpc_horizon_max"} and sync_ui and dpg.does_item_exist("ui_opt_mpc_horizon_range"):
            lo_i = int(getattr(self, "optimization_mpc_horizon_min", value))
            hi_i = int(getattr(self, "optimization_mpc_horizon_max", value))
            dpg.set_value("ui_opt_mpc_horizon_range", [int(min(lo_i, hi_i)), int(max(lo_i, hi_i))])

        self._save_optimization_preferences()
        return True

    def _set_optimization_float_param(self, field, app_data, sync_ui):
        bounds = self._optimization_float_bounds()
        if field not in bounds:
            return False

        value = float(getattr(self, field, 0.0))
        lo, hi = bounds[field]
        value = clamp_float(app_data, float(lo), float(hi), float(value))
        setattr(self, field, value)

        if field == "optimization_runtime_speed_scale":
            with self.state.lock:
                self.state.optimization_speed_scale = float(value)

        mpc_range_pairs = {
            "optimization_mpc_q_min": ("optimization_mpc_q_min", "optimization_mpc_q_max", "ui_opt_mpc_q_range"),
            "optimization_mpc_q_max": ("optimization_mpc_q_min", "optimization_mpc_q_max", "ui_opt_mpc_q_range"),
            "optimization_mpc_r_min": ("optimization_mpc_r_min", "optimization_mpc_r_max", "ui_opt_mpc_r_range"),
            "optimization_mpc_r_max": ("optimization_mpc_r_min", "optimization_mpc_r_max", "ui_opt_mpc_r_range"),
            "optimization_mpc_lf_min": ("optimization_mpc_lf_min", "optimization_mpc_lf_max", "ui_opt_mpc_lf_range"),
            "optimization_mpc_lf_max": ("optimization_mpc_lf_min", "optimization_mpc_lf_max", "ui_opt_mpc_lf_range"),
            "optimization_mpc_ld_min": ("optimization_mpc_ld_min", "optimization_mpc_ld_max", "ui_opt_mpc_ld_range"),
            "optimization_mpc_ld_max": ("optimization_mpc_ld_min", "optimization_mpc_ld_max", "ui_opt_mpc_ld_range"),
        }
        if field in mpc_range_pairs and sync_ui:
            lo_field, hi_field, range_tag = mpc_range_pairs[field]
            if dpg.does_item_exist(range_tag):
                lo_v = float(getattr(self, lo_field, 0.0))
                hi_v = float(getattr(self, hi_field, 0.0))
                dpg.set_value(range_tag, [float(min(lo_v, hi_v)), float(max(lo_v, hi_v))])

        self._save_optimization_preferences()
        return True

    def _sync_optimization_search_space_checkboxes(self):
        self._sync_optimization_material_profile_controls()

        if dpg.does_item_exist("ui_opt_controller_types"):
            selected_types = self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES))
            dpg.set_value("ui_opt_controller_types", str((selected_types or [ui_defaults.DEFAULT_CONTROLLER_TYPE])[0]))
        if dpg.does_item_exist("ui_opt_input_filter_methods"):
            selected_methods = self._selected_input_filter_methods(getattr(self, "optimization_input_filter_methods_text", ""))
            dpg.set_value(
                "ui_opt_input_filter_methods",
                str(
                    (selected_methods or [getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")])[0]
                ),
            )

        selected_families = set(self._selected_sensor_families_no_default(getattr(self, "optimization_sensor_families_text", "")))
        for family_name, tag in dict(getattr(self, "optimization_sensor_family_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(family_name) in selected_families)

        selected_material_presets = set(self._selected_material_presets(getattr(self, "optimization_material_presets_text", "")))
        for family_name, tag in dict(getattr(self, "optimization_material_preset_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(family_name) in selected_material_presets)

        selected_object_material_presets = set(self._selected_object_material_presets(getattr(self, "optimization_object_material_presets_text", "")))
        for preset_name, tag in dict(getattr(self, "optimization_object_material_preset_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(preset_name) in selected_object_material_presets)

        selected_controller_types = set(self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)))
        for controller_type, tag in dict(getattr(self, "optimization_controller_type_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(controller_type).upper() in selected_controller_types)

        selected_scenarios = set(self._selected_scenario_ids(getattr(self, "optimization_scenarios_text", "")))
        for scenario_id, tag in dict(getattr(self, "optimization_scenario_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(scenario_id) in selected_scenarios)

    def _sync_optimization_material_profile_controls(self):
        tip_body = self._selected_optimization_material_body_type()
        self.optimization_material_backend_body_type = tip_body

        if dpg.does_item_exist("ui_opt_material_backend_body"):
            dpg.set_value("ui_opt_material_backend_body", tip_body)

        available_profiles = [str(v) for v in list(self._tip_profile_items_for_body(tip_body))]
        allowed_profiles = set(available_profiles)

        selected = [
            profile
            for profile in self._selected_material_presets(getattr(self, "optimization_material_presets_text", ""))
            if profile in allowed_profiles
        ]
        if not selected:
            fallback = sensor_defaults.canonical_tip_material_profile(sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)
            selected = [fallback] if fallback in allowed_profiles else list(available_profiles[:1])
        self.optimization_material_presets_text = ", ".join(selected)

        fixed_profile = sensor_defaults.canonical_tip_material_profile(
            getattr(self, "optimization_material_fixed_family", (selected[0] if selected else sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))
        )
        if fixed_profile not in allowed_profiles:
            fixed_profile = selected[0] if selected else (available_profiles[0] if available_profiles else sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)
        self.optimization_material_fixed_family = str(fixed_profile)

        parent_tag = "ui_opt_material_presets_group"
        if dpg.does_item_exist(parent_tag):
            for chk_tag in dict(getattr(self, "optimization_material_preset_checkbox_tags", {}) or {}).values():
                if dpg.does_item_exist(chk_tag):
                    dpg.delete_item(chk_tag)
            self.optimization_material_preset_checkbox_tags = {}

            selected_set = set(selected)
            for idx, preset_name in enumerate(available_profiles):
                chk_tag = f"ui_opt_material_preset_cb_{idx}"
                self.optimization_material_preset_checkbox_tags[preset_name] = chk_tag
                dpg.add_checkbox(
                    label=preset_name,
                    default_value=(preset_name in selected_set),
                    callback=self._set_optimization_selector_checkbox,
                    user_data={"kind": "material_preset", "value": preset_name},
                    parent=parent_tag,
                    tag=chk_tag,
                )

        if dpg.does_item_exist("ui_opt_material_fixed_family"):
            dpg.configure_item("ui_opt_material_fixed_family", items=available_profiles)
            dpg.set_value("ui_opt_material_fixed_family", str(self.optimization_material_fixed_family))

    def _sync_optimization_controller_gene_checkboxes(self):
        selected = set(self._selected_gene_set(getattr(self, "optimization_controller_genes_text", "")))
        for gene, tag in dict(getattr(self, "optimization_controller_gene_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(gene) in selected)
        for gene, tag in dict(getattr(self, "optimization_controller_gene_run_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(gene) in selected)

    def _sync_optimization_section_visibility(self):
        coevolve_material = bool(getattr(self, "optimization_coevolve_material", True))
        coevolve_controller = bool(getattr(self, "optimization_coevolve_controller", True))
        material_mode = self._selected_material_mode(getattr(self, "optimization_material_mode", "continuous"))

        if dpg.does_item_exist("ui_opt_material_ranges_group"):
            dpg.configure_item("ui_opt_material_ranges_group", show=(coevolve_material and material_mode == "continuous"))
        if dpg.does_item_exist("ui_opt_material_fixed_cont_group"):
            dpg.configure_item("ui_opt_material_fixed_cont_group", show=((not coevolve_material) and material_mode == "continuous"))
        if dpg.does_item_exist("ui_opt_material_presets_tree"):
            dpg.configure_item("ui_opt_material_presets_tree", show=(coevolve_material and material_mode == "preset_subset"))
        if dpg.does_item_exist("ui_opt_object_material_presets_tree"):
            dpg.configure_item("ui_opt_object_material_presets_tree", show=(not coevolve_material))
        if dpg.does_item_exist("ui_opt_material_fixed_family_group"):
            dpg.configure_item("ui_opt_material_fixed_family_group", show=((not coevolve_material) and material_mode == "preset_subset"))

        selected_controller_types = set(self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)))
        if dpg.does_item_exist("ui_opt_controller_shared_group"):
            dpg.configure_item("ui_opt_controller_shared_group", show=coevolve_controller)
        if dpg.does_item_exist("ui_opt_controller_pid_group"):
            dpg.configure_item("ui_opt_controller_pid_group", show=(coevolve_controller and ("PID" in selected_controller_types)))
        if dpg.does_item_exist("ui_opt_controller_mpc_group"):
            dpg.configure_item("ui_opt_controller_mpc_group", show=(coevolve_controller and ("MPC" in selected_controller_types)))
        if dpg.does_item_exist("ui_opt_controller_fixed_group"):
            dpg.configure_item("ui_opt_controller_fixed_group", show=(not coevolve_controller))

        algorithm = self._selected_optimization_algorithm(getattr(self, "optimization_algorithm", ""))
        if dpg.does_item_exist("ui_opt_algorithm_ga_tree"):
            dpg.configure_item("ui_opt_algorithm_ga_tree", show=(algorithm == "ga_elite"))
        if dpg.does_item_exist("ui_opt_algorithm_cma_tree"):
            dpg.configure_item("ui_opt_algorithm_cma_tree", show=(algorithm == "cmaes_cov"))

    def _sync_optimization_saved_result_list(self):
        items = self.state.get_saved_optimization_results()
        if dpg.does_item_exist("ui_opt_saved_result_combo"):
            dpg.configure_item("ui_opt_saved_result_combo", items=items)
            selected = str(getattr(self, "optimization_selected_saved_result", "") or "")
            if selected not in items:
                selected = items[0] if items else ""
                self.optimization_selected_saved_result = selected
            if selected:
                dpg.set_value("ui_opt_saved_result_combo", selected)

    def _sync_optimization_best_candidate_combo(self):
        with self.state.lock:
            ranked = list(getattr(self.state, "optimization_best_candidates", []) or [])

        items = []
        self.optimization_best_candidate_map = {}
        for idx, row in enumerate(ranked, start=1):
            label = self._build_candidate_label(idx, row)
            items.append(label)
            self.optimization_best_candidate_map[label] = dict(row)

        if dpg.does_item_exist("ui_opt_best_candidate_combo"):
            dpg.configure_item("ui_opt_best_candidate_combo", items=items)
            selected = str(getattr(self, "optimization_selected_best_candidate", "") or "")
            if selected not in items:
                selected = items[0] if items else ""
                self.optimization_selected_best_candidate = selected
            if selected:
                dpg.set_value("ui_opt_best_candidate_combo", selected)

    def _start_optimization(self, sender=None, app_data=None, user_data=None):
        pop_size = int(np.clip(
            int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            ui_defaults.OPTIMIZATION_POPULATION_SIZE_MIN,
            ui_defaults.OPTIMIZATION_POPULATION_SIZE_MAX,
        ))
        normalized_workers = self._normalize_optimization_parallel_workers(
            getattr(
                self,
                "optimization_parallel_workers",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1),
            ),
            pop_size,
        )
        if int(pop_size % max(1, int(normalized_workers))) != 0:
            with self.state.lock:
                self.state.optimization_status = (
                    "invalid parallel workers: value must divide population size"
                )
            return
        if int(getattr(self, "optimization_parallel_workers", normalized_workers)) != int(normalized_workers):
            self.optimization_parallel_workers = int(normalized_workers)
            self._save_optimization_preferences()
        if dpg.does_item_exist("ui_opt_parallel_workers"):
            self._sync_optimization_parallel_workers_ui()

        if bool(getattr(self, "optimization_run_headless", False)):
            self._capture_optimization_current_run_params(headless=True)
            self._launch_headless_optimization_all_robots(sender=sender, app_data=app_data, user_data=user_data)
            return

        if self.optimization_worker_thread is not None and self.optimization_worker_thread.is_alive():
            return

        with self.state.lock:
            if bool(getattr(self.state, "optimization_running", False)):
                return
            self.state.optimization_speed_scale = float(np.clip(
                float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
                ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
                ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
            ))
            self.state.optimization_preview_done = False
            self.state.optimization_fidelity_profile = str(
                ui_defaults.canonical_optimization_fidelity_profile(
                    getattr(self, "optimization_fidelity_profile", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful"))
                )
            )

        self._capture_optimization_current_run_params(headless=False)
        self._optimization_stop_event = None

        self.optimization_worker_thread = threading.Thread(
            target=self._run_optimization_worker,
            daemon=True,
            name="OptimizationWorker",
        )
        self.optimization_worker_thread.start()

    def _import_saved_optimization_result(self, sender=None, app_data=None, user_data=None):
        selected = str(getattr(self, "optimization_selected_saved_result", "") or "")
        if not selected and dpg.does_item_exist("ui_opt_saved_result_combo"):
            selected = str(dpg.get_value("ui_opt_saved_result_combo") or "")
        if not selected:
            return

        payload = self.state.load_optimization_result(selected)
        if not isinstance(payload, dict):
            return

        loaded = payload.get("best_candidates", [])
        if not isinstance(loaded, list):
            loaded = []
        loaded_batch_best = payload.get("batch_best_candidates", [])
        if not isinstance(loaded_batch_best, list):
            loaded_batch_best = []

        normalized = []
        for row in loaded:
            if not isinstance(row, dict):
                continue
            normalized.append(
                {
                    "candidate": dict(row.get("candidate", {}) or {}),
                    "fitness": float(row.get("fitness", float("-inf"))),
                    "metrics": dict(row.get("metrics", {}) or {}),
                    "generation": int(row.get("generation", 0) or 0),
                }
            )

        normalized_batch_best = []
        for row in loaded_batch_best:
            if not isinstance(row, dict):
                continue
            normalized_batch_best.append(
                {
                    "candidate": dict(row.get("candidate", {}) or {}),
                    "fitness": float(row.get("fitness", float("-inf"))),
                    "metrics": dict(row.get("metrics", {}) or {}),
                    "generation": int(row.get("generation", 0) or 0),
                    "batch_index": int(row.get("batch_index", 0) or 0),
                }
            )
        with self.state.lock:
            self.state.optimization_best_candidates = normalized[: int(ui_defaults.OPTIMIZATION_RESULT_TOP_K)]
            self.state.optimization_batch_best_history.clear()
            self.state.optimization_batch_best_history.extend(normalized_batch_best)
            self.state.optimization_status = f"loaded {selected}"

        self._sync_optimization_best_candidate_combo()
        self._sync_optimization_star_plot_series()

    def _sync_optimization_runtime_feedback(self):
        with self.state.lock:
            status = str(getattr(self.state, "optimization_status", "idle") or "idle")
            running = bool(getattr(self.state, "optimization_running", False))
            stop_requested = bool(getattr(self.state, "optimization_stop_requested", False))
            generation = int(getattr(self.state, "optimization_generation", 0) or 0)
            best = float(getattr(self.state, "optimization_best_fitness", float("-inf")))

        if dpg.does_item_exist("ui_opt_status"):
            dpg.set_value("ui_opt_status", status)
        if dpg.does_item_exist("ui_opt_generation"):
            dpg.set_value("ui_opt_generation", f"generation: {generation}")
        if dpg.does_item_exist("ui_opt_best"):
            if np.isfinite(best):
                dpg.set_value("ui_opt_best", f"best fitness: {best:.4f}")
            else:
                dpg.set_value("ui_opt_best", "best fitness: -")

        if dpg.does_item_exist("ui_btn_opt_start"):
            dpg.configure_item("ui_btn_opt_start", enabled=(not running))
        if dpg.does_item_exist("ui_btn_opt_stop"):
            dpg.configure_item("ui_btn_opt_stop", enabled=(running and (not stop_requested)))

        if dpg.does_item_exist("ui_opt_current_sim_params"):
            dpg.set_value("ui_opt_current_sim_params", self._optimization_current_sim_params_text())

        self._sync_optimization_best_candidate_combo()
        self._sync_optimization_saved_result_list()

    def _update_optimization_plot_series(self):
        with self.state.lock:
            mean_hist = list(getattr(self.state, "optimization_generation_history", []))
            best_hist = list(getattr(self.state, "optimization_best_history", []))

        mean_y = [float(v) for v in mean_hist]
        best_y = [float(v) for v in best_hist]

        signature = (
            len(mean_y),
            len(best_y),
            (mean_y[-1] if mean_y else None),
            (best_y[-1] if best_y else None),
        )
        if signature == getattr(self, "_optimization_plot_signature", None):
            return

        self._optimization_plot_signature = signature

        x_cache = getattr(self, "_optimization_plot_x_cache", None)
        max_len = max(len(mean_y), len(best_y))
        if not isinstance(x_cache, list) or len(x_cache) < max_len:
            x_cache = [float(i + 1) for i in range(max_len)]
            self._optimization_plot_x_cache = x_cache

        x_mean = x_cache[:len(mean_y)]
        x_best = x_cache[:len(best_y)]

        if dpg.does_item_exist("s_opt_avg"):
            dpg.set_value("s_opt_avg", [x_mean, mean_y])
        if dpg.does_item_exist("s_opt_best"):
            dpg.set_value("s_opt_best", [x_best, best_y])

        y_values = mean_y + best_y
        if dpg.does_item_exist("x_axis_opt"):
            max_x = max(max_len, 1)
            dpg.set_axis_limits("x_axis_opt", 1.0, float(max_x) + 0.25)

        if dpg.does_item_exist("y_axis_opt"):
            if y_values:
                lo = float(min(y_values))
                hi = float(max(y_values))
                if hi <= lo:
                    hi = lo + 1.0
                pad = max(0.01, 0.1 * (hi - lo))
                dpg.set_axis_limits("y_axis_opt", lo - pad, hi + pad)
            else:
                dpg.set_axis_limits("y_axis_opt", -1.0, 1.0)

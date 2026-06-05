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
from robot_grasp.optimization.fitness_grid import (
    FITNESS_GRID_COMPONENTS,
    FITNESS_GRID_SAMPLE_COUNT_MIN,
    coerce_fitness_grid_sample_count,
)
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.dashboard.analysis.headless import OptimizationHeadlessMixin
from robot_grasp.ui.dashboard.analysis.orchestration import OptimizationOrchestrationMixin
from robot_grasp.ui.dashboard.helpers.normalization import (
    clamp_float,
    clamp_int,
    normalize_range_pair,
)


_OPTIMIZATION_ETA_AVERAGE_WINDOW = 5
_FITNESS_GRID_SAMPLE_UI_MAX = 99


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

    @staticmethod
    def _format_optimization_eta_duration(duration_s: float) -> str:
        """Format a wall-clock duration for compact optimization feedback."""
        seconds = int(max(0.0, round(float(duration_s))))
        if seconds < 1:
            return "<1s"
        if seconds < 60:
            return f"{seconds}s"

        minutes, remaining_seconds = divmod(seconds, 60)
        if minutes < 60:
            if remaining_seconds:
                return f"{minutes}m {remaining_seconds:02d}s"
            return f"{minutes}m"

        hours, remaining_minutes = divmod(minutes, 60)
        if hours < 24:
            return f"{hours}h {remaining_minutes:02d}m"

        days, remaining_hours = divmod(hours, 24)
        return f"{days}d {remaining_hours:02d}h"

    @classmethod
    def _optimization_eta_text(
        cls,
        *,
        running: bool,
        status: str,
        total_generations: int,
        duration_history: list[float],
    ) -> str:
        """Return ETA text from recent completed generation durations."""
        status_text = str(status or "").strip().lower()
        if not bool(running):
            if status_text.startswith("finished"):
                return "eta: complete"
            return "eta: -"

        generation_count = int(max(0, int(total_generations or 0)))
        duration_values = []
        for raw_duration in list(duration_history or []):
            try:
                duration_value = float(raw_duration)
            except (TypeError, ValueError):
                continue
            if np.isfinite(duration_value) and duration_value > 0.0:
                duration_values.append(duration_value)

        if generation_count <= 0 or not duration_values:
            return "eta: estimating..."

        completed_generations = min(len(duration_values), generation_count)
        remaining_generations = max(0, generation_count - completed_generations)
        if remaining_generations <= 0:
            return "eta: finishing..."

        recent_durations = duration_values[-_OPTIMIZATION_ETA_AVERAGE_WINDOW:]
        average_duration_s = float(np.mean(recent_durations))
        if (not np.isfinite(average_duration_s)) or average_duration_s <= 0.0:
            return "eta: estimating..."

        remaining_duration_s = average_duration_s * float(remaining_generations)
        return (
            f"eta: ~{cls._format_optimization_eta_duration(remaining_duration_s)} "
            f"(avg {cls._format_optimization_eta_duration(average_duration_s)}/gen)"
        )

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
            "optimization_material_range_scope",
            "optimization_material_family_ranges_json",
            "optimization_material_backend_body_type",
            "optimization_material_presets_text",
            "optimization_material_preset_scope",
            "optimization_material_family_presets_json",
            "optimization_noise_quality_presets_text",
            "optimization_object_material_presets_text",
            "optimization_material_fixed_family",
            "optimization_controller_types_text",
            "optimization_input_filter_methods_text",
            "optimization_controller_genes_text",
            "optimization_algorithm",
            "optimization_sensor_family_evolution_mode",
        }
        if field not in text_fields:
            return False

        setattr(self, field, str(app_data or "").strip())

        if field == "optimization_sensor_family_evolution_mode":
            self.optimization_sensor_family_evolution_mode = self._selected_sensor_family_evolution_mode(app_data)
            if sync_ui:
                self._sync_optimization_sensor_family_mode_ui()
                self._sync_optimization_population_combo()

        if field == "optimization_input_filter_methods_text":
            selected_methods = self._selected_input_filter_methods(getattr(self, "optimization_input_filter_methods_text", ""))
            self.optimization_input_filter_methods_text = ", ".join(selected_methods)
            if sync_ui and dpg.does_item_exist("ui_opt_input_filter_methods"):
                dpg.set_value("ui_opt_input_filter_methods", str((selected_methods or [getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")])[0]))

        if field == "optimization_material_backend_body_type":
            self.optimization_material_backend_body_type = self._selected_optimization_material_body_type()
            if sync_ui:
                self._sync_optimization_material_profile_controls()
                self._sync_optimization_material_family_preset_controls()

        if field == "optimization_algorithm":
            self.optimization_algorithm = self._selected_optimization_algorithm(getattr(self, "optimization_algorithm", ""))
            if sync_ui and dpg.does_item_exist("ui_opt_algorithm"):
                dpg.set_value("ui_opt_algorithm", self.optimization_algorithm)
            if sync_ui:
                self._sync_optimization_section_visibility()

        if field in {"optimization_material_mode", "optimization_controller_types_text"} and sync_ui:
            if field == "optimization_material_mode":
                self._sync_optimization_material_family_preset_controls()
            self._sync_optimization_section_visibility()

        if field == "optimization_material_range_scope":
            self.optimization_material_range_scope = self._selected_material_range_scope(app_data)
            if sync_ui:
                self._sync_optimization_material_family_range_controls()
                self._sync_optimization_section_visibility()

        if field == "optimization_material_family_ranges_json" and sync_ui:
            self._sync_optimization_material_family_range_controls()

        if field == "optimization_material_preset_scope":
            self.optimization_material_preset_scope = self._selected_material_preset_scope(app_data)
            if sync_ui:
                self._sync_optimization_material_family_preset_controls()
                self._sync_optimization_section_visibility()

        if field == "optimization_material_family_presets_json" and sync_ui:
            self._sync_optimization_material_family_preset_controls()

        if field in {"optimization_controller_types_text", "optimization_input_filter_methods_text"} and sync_ui:
            self._sync_optimization_evolution_plot_series()

        self._save_optimization_preferences()
        return True

    def _optimization_sensor_family_mode_button_label(self) -> str:
        """Return compact label for the sensor-family evolution mode button."""

        if self._optimization_evolves_sensor_family():
            return "Sensor Mode: Genome Gene"
        return "Sensor Mode: Split Population"

    def _sync_optimization_sensor_family_mode_ui(self) -> None:
        """Synchronize the sensor-family mode toggle button label."""

        if dpg.does_item_exist("ui_opt_sensor_family_evolution_mode"):
            dpg.configure_item(
                "ui_opt_sensor_family_evolution_mode",
                label=self._optimization_sensor_family_mode_button_label(),
            )

    def _toggle_optimization_sensor_family_mode(self, sender=None, app_data=None, user_data=None) -> None:
        """Toggle between split-population and genome-encoded sensor families."""

        _ = sender
        _ = app_data
        _ = user_data
        if self._optimization_evolves_sensor_family():
            next_mode = getattr(ui_defaults, "OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_SEPARATE", "separate_population")
        else:
            next_mode = getattr(ui_defaults, "OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_GENE", "genome")
        self.optimization_sensor_family_evolution_mode = self._selected_sensor_family_evolution_mode(next_mode)
        self._sync_optimization_sensor_family_mode_ui()
        self._sync_optimization_population_combo()
        self._save_optimization_preferences()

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
        }
        int_fields.update(self._fitness_grid_sample_count_fields())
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
        elif field in self._fitness_grid_sample_count_fields():
            value = coerce_fitness_grid_sample_count(app_data, value or 1)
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
        if field == "optimization_parallel_workers" and sync_ui:
            self._sync_optimization_population_combo()
        if field in self._fitness_grid_sample_count_fields() and sync_ui:
            for component in FITNESS_GRID_COMPONENTS:
                if component.sample_count_field == field:
                    tag = f"ui_opt_fit_{component.key}_samples"
                    if dpg.does_item_exist(tag):
                        ui_value = max(
                            int(FITNESS_GRID_SAMPLE_COUNT_MIN),
                            min(int(_FITNESS_GRID_SAMPLE_UI_MAX), int(value)),
                        )
                        dpg.set_value(tag, str(int(ui_value)))
                    break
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
        self._sync_optimization_material_family_range_controls()
        self._sync_optimization_material_family_preset_controls()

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

        selected_noise_presets = set(
            self._selected_noise_presets(
                getattr(
                    self,
                    "optimization_noise_quality_presets_text",
                    ui_defaults.DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT,
                )
            )
        )
        for preset_name, tag in dict(getattr(self, "optimization_noise_preset_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(preset_name) in selected_noise_presets)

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

    @staticmethod
    def _optimization_material_family_range_tag_token(family_name):
        """Return a stable DearPyGui tag suffix for a sensor family."""
        token = str(family_name or "").strip().lower()
        return "".join(ch if ch.isalnum() else "_" for ch in token) or "family"

    def _optimization_material_range_scope_button_label(self):
        """Return button text for the active material range scope."""
        scope = self._selected_material_range_scope(getattr(self, "optimization_material_range_scope", "general"))
        return "Material Ranges: Per Family" if scope == "specific" else "Material Ranges: General"

    def _toggle_optimization_material_range_scope(self, sender=None, app_data=None, user_data=None):
        """Toggle material optimization ranges between shared and per-family modes."""
        _ = sender
        _ = app_data
        _ = user_data
        current = self._selected_material_range_scope(getattr(self, "optimization_material_range_scope", "general"))
        self.optimization_material_range_scope = "specific" if current == "general" else "general"
        if self.optimization_material_range_scope == "specific":
            self.optimization_material_family_ranges_json = self._normalized_optimization_material_family_ranges_json()
        self._sync_optimization_material_family_range_controls()
        self._sync_optimization_section_visibility()
        self._save_optimization_preferences()

    def _optimization_material_preset_scope_button_label(self):
        """Return button text for the active material preset scope."""
        scope = self._selected_material_preset_scope(getattr(self, "optimization_material_preset_scope", "general"))
        return "Material Presets: Per Family" if scope == "specific" else "Material Presets: General"

    def _toggle_optimization_material_preset_scope(self, sender=None, app_data=None, user_data=None):
        """Toggle material preset optimization between shared and per-family modes."""
        _ = sender
        _ = app_data
        _ = user_data
        current = self._selected_material_preset_scope(getattr(self, "optimization_material_preset_scope", "general"))
        self.optimization_material_preset_scope = "specific" if current == "general" else "general"
        if self.optimization_material_preset_scope == "specific":
            self.optimization_material_family_presets_json = self._normalized_optimization_material_family_presets_json()
        self._sync_optimization_material_family_preset_controls()
        self._sync_optimization_section_visibility()
        self._save_optimization_preferences()

    def _set_optimization_material_family_range_param(self, sender=None, app_data=None, user_data=None):
        """Handle one per-family material range input update."""
        _ = sender
        payload = dict(user_data or {}) if isinstance(user_data, dict) else {}
        family_key = self._material_range_family_key(payload.get("family", ""))
        field_name = str(payload.get("field", "") or "")
        normalized_pair = self._set_optimization_material_family_range_value(family_key, field_name, app_data)
        if not normalized_pair:
            return

        range_name = field_name.rsplit("_", 1)[0]
        tag_payload = dict(getattr(self, "optimization_material_family_range_tags", {}) or {}).get(family_key, {})
        range_tags = dict(tag_payload.get(range_name, {}) or {})
        min_tag = range_tags.get("min", "")
        max_tag = range_tags.get("max", "")
        if min_tag and dpg.does_item_exist(min_tag):
            dpg.set_value(min_tag, float(normalized_pair[0]))
        if max_tag and dpg.does_item_exist(max_tag):
            dpg.set_value(max_tag, float(normalized_pair[1]))
        self._save_optimization_preferences()

    def _sync_optimization_material_family_range_controls(self):
        """Rebuild per-family material range controls for the selected families."""
        scope = self._selected_material_range_scope(getattr(self, "optimization_material_range_scope", "general"))
        self.optimization_material_range_scope = scope
        if dpg.does_item_exist("ui_opt_material_range_scope_toggle"):
            dpg.configure_item(
                "ui_opt_material_range_scope_toggle",
                label=self._optimization_material_range_scope_button_label(),
                width=260,
            )

        parent_tag = "ui_opt_material_family_ranges_group"
        if not dpg.does_item_exist(parent_tag):
            return

        for tag_payload in dict(getattr(self, "optimization_material_family_range_tags", {}) or {}).values():
            group_tag = str(dict(tag_payload or {}).get("group", ""))
            if group_tag and dpg.does_item_exist(group_tag):
                dpg.delete_item(group_tag)
        self.optimization_material_family_range_tags = {}

        if scope != "specific":
            return

        selected_families = self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        ranges_by_family = self._optimization_material_family_ranges_for_selection(selected_families)
        self.optimization_material_family_ranges_json = self._normalized_optimization_material_family_ranges_json()
        range_input_width = 120
        for family_name in selected_families:
            family_key = self._material_range_family_key(family_name)
            if not family_key:
                continue
            range_payload = dict(ranges_by_family.get(family_key, {}) or {})
            tag_suffix = self._optimization_material_family_range_tag_token(family_key)
            group_tag = f"ui_opt_material_family_range_group_{tag_suffix}"
            tag_payload = {"group": group_tag}
            with dpg.group(parent=parent_tag, tag=group_tag):
                dpg.add_separator()
                dpg.add_text(f"{family_key} Material | (min,max)", color=(180, 180, 180, 255))
                for range_name, label, value_format in (
                    ("young", "Young", "%.0f"),
                    ("damping", "Damping", "%.4f"),
                    ("poisson", "Poisson", "%.4f"),
                ):
                    pair = list(range_payload.get(range_name, []))
                    if len(pair) < 2:
                        continue
                    min_tag = f"ui_opt_material_{tag_suffix}_{range_name}_min"
                    max_tag = f"ui_opt_material_{tag_suffix}_{range_name}_max"
                    tag_payload[range_name] = {"min": min_tag, "max": max_tag}
                    dpg.add_text(label, color=(180, 180, 180, 255))
                    with dpg.group(horizontal=True):
                        dpg.add_input_float(
                            label="",
                            default_value=float(pair[0]),
                            callback=self._set_optimization_material_family_range_param,
                            user_data={"family": family_key, "field": f"{range_name}_min"},
                            width=range_input_width,
                            format=value_format,
                            tag=min_tag,
                        )
                        dpg.add_input_float(
                            label="",
                            default_value=float(pair[1]),
                            callback=self._set_optimization_material_family_range_param,
                            user_data={"family": family_key, "field": f"{range_name}_max"},
                            width=range_input_width,
                            format=value_format,
                            tag=max_tag,
                        )
            self.optimization_material_family_range_tags[family_key] = tag_payload

    def _sync_optimization_material_family_preset_controls(self):
        """Rebuild per-family material preset controls for selected families."""
        scope = self._selected_material_preset_scope(getattr(self, "optimization_material_preset_scope", "general"))
        self.optimization_material_preset_scope = scope
        if dpg.does_item_exist("ui_opt_material_preset_scope_toggle"):
            dpg.configure_item(
                "ui_opt_material_preset_scope_toggle",
                label=self._optimization_material_preset_scope_button_label(),
                width=260,
            )

        parent_tag = "ui_opt_material_family_presets_group"
        if not dpg.does_item_exist(parent_tag):
            return

        for tag_payload in dict(getattr(self, "optimization_material_family_preset_tags", {}) or {}).values():
            group_tag = str(dict(tag_payload or {}).get("group", ""))
            if group_tag and dpg.does_item_exist(group_tag):
                dpg.delete_item(group_tag)
        self.optimization_material_family_preset_tags = {}

        if scope != "specific":
            return

        selected_families = self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        presets_by_family = self._optimization_material_family_presets_for_selection(selected_families)
        self.optimization_material_family_presets_json = self._normalized_optimization_material_family_presets_json()
        available_profiles = [
            str(profile_name)
            for profile_name in list(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))
        ]
        for family_name in selected_families:
            family_key = self._material_range_family_key(family_name)
            if not family_key:
                continue
            selected_set = set(presets_by_family.get(family_key, self._optimization_shared_material_presets_payload()))
            tag_suffix = self._optimization_material_family_range_tag_token(family_key)
            group_tag = f"ui_opt_material_family_preset_group_{tag_suffix}"
            tag_payload = {"group": group_tag}
            with dpg.group(parent=parent_tag, tag=group_tag):
                dpg.add_separator()
                dpg.add_text(f"{family_key} Presets", color=(180, 180, 180, 255))
                for idx, preset_name in enumerate(available_profiles):
                    chk_tag = f"ui_opt_material_family_preset_cb_{tag_suffix}_{idx}"
                    tag_payload[preset_name] = chk_tag
                    dpg.add_checkbox(
                        label=preset_name,
                        default_value=(preset_name in selected_set),
                        callback=self._set_optimization_selector_checkbox,
                        user_data={"kind": "material_family_preset", "family": family_key, "value": preset_name},
                        tag=chk_tag,
                    )
            self.optimization_material_family_preset_tags[family_key] = tag_payload

    def _after_optimization_selector_checkbox(self, kind):
        """Refresh dashboard controls affected by selector checkbox changes."""
        if str(kind or "").strip().lower() == "sensor_family":
            self._sync_optimization_material_family_range_controls()
            self._sync_optimization_material_family_preset_controls()
            self._sync_optimization_population_combo()
        if str(kind or "").strip().lower() == "material_family_preset":
            self._sync_optimization_material_family_preset_controls()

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
        material_range_scope = self._selected_material_range_scope(getattr(self, "optimization_material_range_scope", "general"))
        material_preset_scope = self._selected_material_preset_scope(getattr(self, "optimization_material_preset_scope", "general"))

        if dpg.does_item_exist("ui_opt_material_ranges_group"):
            dpg.configure_item(
                "ui_opt_material_ranges_group",
                show=(coevolve_material and material_mode == "continuous" and material_range_scope == "general"),
            )
        if dpg.does_item_exist("ui_opt_material_family_ranges_group"):
            dpg.configure_item(
                "ui_opt_material_family_ranges_group",
                show=(coevolve_material and material_mode == "continuous" and material_range_scope == "specific"),
            )
        if dpg.does_item_exist("ui_opt_material_range_scope_toggle"):
            dpg.configure_item(
                "ui_opt_material_range_scope_toggle",
                show=(coevolve_material and material_mode == "continuous"),
                label=self._optimization_material_range_scope_button_label(),
                width=260,
            )
        if dpg.does_item_exist("ui_opt_material_fixed_cont_group"):
            dpg.configure_item("ui_opt_material_fixed_cont_group", show=((not coevolve_material) and material_mode == "continuous"))
        if dpg.does_item_exist("ui_opt_material_presets_tree"):
            dpg.configure_item(
                "ui_opt_material_presets_tree",
                show=(coevolve_material and material_mode == "preset_subset" and material_preset_scope == "general"),
            )
        if dpg.does_item_exist("ui_opt_material_preset_scope_toggle"):
            dpg.configure_item(
                "ui_opt_material_preset_scope_toggle",
                show=(coevolve_material and material_mode == "preset_subset"),
                label=self._optimization_material_preset_scope_button_label(),
                width=260,
            )
        if dpg.does_item_exist("ui_opt_material_family_presets_group"):
            dpg.configure_item(
                "ui_opt_material_family_presets_group",
                show=(coevolve_material and material_mode == "preset_subset" and material_preset_scope == "specific"),
            )
        if dpg.does_item_exist("ui_opt_object_material_presets_tree"):
            dpg.configure_item("ui_opt_object_material_presets_tree", show=(not coevolve_material))
        if dpg.does_item_exist("ui_opt_material_fixed_family_group"):
            dpg.configure_item("ui_opt_material_fixed_family_group", show=((not coevolve_material) and material_mode == "preset_subset"))

        selected_controller_types = set(self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)))
        if dpg.does_item_exist("ui_opt_controller_shared_group"):
            dpg.configure_item("ui_opt_controller_shared_group", show=coevolve_controller)
        if dpg.does_item_exist("ui_opt_filtering_group"):
            dpg.configure_item("ui_opt_filtering_group", show=coevolve_controller)
        if dpg.does_item_exist("ui_opt_controller_pid_group"):
            dpg.configure_item("ui_opt_controller_pid_group", show=(coevolve_controller and ("PID" in selected_controller_types)))
        if dpg.does_item_exist("ui_opt_controller_mpc_group"):
            dpg.configure_item("ui_opt_controller_mpc_group", show=(coevolve_controller and ("MPC" in selected_controller_types)))
        if dpg.does_item_exist("ui_opt_controller_fixed_group"):
            dpg.configure_item("ui_opt_controller_fixed_group", show=(not coevolve_controller))

        fitness_grid_enabled = bool(getattr(self, "optimization_fitness_grid_enabled", False))
        if dpg.does_item_exist("ui_opt_fitness_fixed_group"):
            dpg.configure_item("ui_opt_fitness_fixed_group", show=(not fitness_grid_enabled))
        if dpg.does_item_exist("ui_opt_fitness_grid_group"):
            dpg.configure_item("ui_opt_fitness_grid_group", show=fitness_grid_enabled)

        algorithm = self._selected_optimization_algorithm(getattr(self, "optimization_algorithm", ""))
        if dpg.does_item_exist("ui_opt_algorithm_ga_tree"):
            dpg.configure_item("ui_opt_algorithm_ga_tree", show=(algorithm == "ga"))
        if dpg.does_item_exist("ui_opt_algorithm_cma_tree"):
            dpg.configure_item("ui_opt_algorithm_cma_tree", show=(algorithm == "cmaes"))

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

        self._capture_optimization_current_run_params(headless=False)
        self._optimization_stop_event = None
        self._optimization_grid_stop_requested = False
        worker_target = (
            self._run_optimization_grid_worker
            if bool(getattr(self, "optimization_fitness_grid_enabled", False))
            else self._run_optimization_worker
        )

        self.optimization_worker_thread = threading.Thread(
            target=worker_target,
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
                    "fitness_components": dict(row.get("fitness_components", {}) or {}),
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
                    "fitness_components": dict(row.get("fitness_components", {}) or {}),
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

    def _sync_optimization_runtime_feedback(self):
        with self.state.lock:
            status = str(getattr(self.state, "optimization_status", "idle") or "idle")
            running = bool(getattr(self.state, "optimization_running", False))
            stop_requested = bool(getattr(self.state, "optimization_stop_requested", False))
            generation = int(getattr(self.state, "optimization_generation", 0) or 0)
            total_generations = int(getattr(self.state, "optimization_total_generations", 0) or 0)
            duration_history = [
                float(value)
                for value in list(getattr(self.state, "optimization_generation_duration_history", []) or [])
            ]
            best = float(getattr(self.state, "optimization_best_fitness", float("-inf")))
            per_family_stats = dict(getattr(self.state, "optimization_per_family_stats", {}) or {})

        if total_generations <= 0:
            total_generations = int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS) or 0)
        eta_text = self._optimization_eta_text(
            running=running,
            status=status,
            total_generations=total_generations,
            duration_history=duration_history,
        )

        if dpg.does_item_exist("ui_opt_status"):
            dpg.set_value("ui_opt_status", status)
        if dpg.does_item_exist("ui_opt_eta"):
            dpg.set_value("ui_opt_eta", eta_text)
        if dpg.does_item_exist("ui_opt_generation"):
            dpg.set_value("ui_opt_generation", f"generation: {generation}")
        if dpg.does_item_exist("ui_opt_best"):
            if np.isfinite(best):
                dpg.set_value("ui_opt_best", f"best fitness: {best:.4f}")
            else:
                dpg.set_value("ui_opt_best", "best fitness: -")

        # Per-family progress rows — show only active families.
        for fam, fam_stats in per_family_stats.items():
            group_tag = f"ui_opt_fam_group_{fam}"
            text_tag = f"ui_opt_fam_{fam}"
            fam_best = float(fam_stats.get("best_fitness", float("-inf")))
            fam_gen = int(fam_stats.get("generation", 0))
            fam_eval = int(fam_stats.get("evaluated", 0))
            fam_cost = float(fam_stats.get("solution_cost_usd", float("nan")))
            fam_sigma = float(fam_stats.get("sigma", float("nan")))
            best_str = f"{fam_best:.4f}" if np.isfinite(fam_best) else "-"
            cost_str = f"${fam_cost:.2f}" if np.isfinite(fam_cost) else "-"
            sigma_str = f"{fam_sigma:.4f}" if np.isfinite(fam_sigma) else "-"
            row_text = f"[{fam}]  best: {best_str}  cost: {cost_str}  gen: {fam_gen}  eval: {fam_eval}  var: {sigma_str}"
            if dpg.does_item_exist(group_tag):
                dpg.configure_item(group_tag, show=True)
            if dpg.does_item_exist(text_tag):
                dpg.set_value(text_tag, row_text)
        # Hide rows for families not in the active set.
        for fam in list(getattr(self, "optimization_per_family_widget_tags", {}) or {}):
            if fam not in per_family_stats:
                group_tag = f"ui_opt_fam_group_{fam}"
                if dpg.does_item_exist(group_tag):
                    dpg.configure_item(group_tag, show=False)

        # Disable Start when no families are selected.
        families_selected = bool(
            self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        )
        if dpg.does_item_exist("ui_btn_opt_start"):
            dpg.configure_item("ui_btn_opt_start", enabled=(not running) and families_selected)
        if dpg.does_item_exist("ui_btn_opt_stop"):
            dpg.configure_item("ui_btn_opt_stop", enabled=(running and (not stop_requested)))

        if dpg.does_item_exist("ui_opt_current_sim_params"):
            dpg.set_value("ui_opt_current_sim_params", self._optimization_current_sim_params_text())

        self._sync_optimization_best_candidate_combo()
        self._sync_optimization_saved_result_list()
        self._sync_optimization_best_individual_rolldown()
        self._sync_optimization_sensor_family_mode_ui()
        self._sync_optimization_population_combo()
        self._sync_optimization_evo_family_filter_combo()

    def _update_optimization_plot_series(self):
        with self.state.lock:
            mean_hist = list(getattr(self.state, "optimization_generation_history", []))
            best_hist = list(getattr(self.state, "optimization_best_history", []))
            per_family_hist = dict(getattr(self.state, "optimization_per_family_best_history", {}) or {})

        mean_y = [float(v) for v in mean_hist]
        best_y = [float(v) for v in best_hist]
        fam_ys = {fam: [float(v) for v in list(hist)] for fam, hist in per_family_hist.items()}

        signature = (
            len(mean_y),
            len(best_y),
            (mean_y[-1] if mean_y else None),
            (best_y[-1] if best_y else None),
            tuple((fam, len(vals)) for fam, vals in sorted(fam_ys.items())),
        )
        if signature == getattr(self, "_optimization_plot_signature", None):
            return

        self._optimization_plot_signature = signature

        max_fam_len = max((len(v) for v in fam_ys.values()), default=0)
        max_len = max(len(mean_y), len(best_y), max_fam_len)
        x_cache = getattr(self, "_optimization_plot_x_cache", None)
        if not isinstance(x_cache, list) or len(x_cache) < max_len:
            x_cache = [float(i + 1) for i in range(max_len)]
            self._optimization_plot_x_cache = x_cache

        x_mean = x_cache[:len(mean_y)]
        x_best = x_cache[:len(best_y)]

        if dpg.does_item_exist("s_opt_avg"):
            dpg.set_value("s_opt_avg", [x_mean, mean_y])
        if dpg.does_item_exist("s_opt_best"):
            dpg.set_value("s_opt_best", [x_best, best_y])

        # Per-family best-fitness curves — only show families active in this run.
        all_y_values = list(mean_y) + list(best_y)
        active_fam_keys = set(fam_ys.keys())
        all_known_fam_keys = set(getattr(self, "optimization_per_family_widget_tags", {}) or {})
        for fam, fam_hist_vals in fam_ys.items():
            tag = f"s_opt_best_{fam}"
            if dpg.does_item_exist(tag) and fam_hist_vals:
                x_fam = x_cache[:len(fam_hist_vals)]
                dpg.set_value(tag, [x_fam, fam_hist_vals])
                dpg.show_item(tag)
                all_y_values.extend(fam_hist_vals)
        for fam in all_known_fam_keys - active_fam_keys:
            tag = f"s_opt_best_{fam}"
            if dpg.does_item_exist(tag):
                dpg.hide_item(tag)

        if dpg.does_item_exist("x_axis_opt"):
            dpg.set_axis_limits("x_axis_opt", 1.0, float(max(max_len, 1)) + 0.25)

        if dpg.does_item_exist("y_axis_opt"):
            finite_y = [v for v in all_y_values if np.isfinite(v)]
            if finite_y:
                lo = float(min(finite_y))
                hi = float(max(finite_y))
                if hi <= lo:
                    hi = lo + 1.0
                pad = max(0.01, 0.1 * (hi - lo))
                dpg.set_axis_limits("y_axis_opt", lo - pad, hi + pad)
            else:
                dpg.set_axis_limits("y_axis_opt", -1.0, 1.0)

    @staticmethod
    def _valid_population_sizes(workers: int, n_families: int, max_pop: int = 128) -> list[int]:
        """Return pop_size values divisible by both workers and n_families."""
        import math
        step = math.lcm(max(1, int(workers)), max(1, int(n_families)))
        return [step * k for k in range(1, max_pop // step + 1) if step * k <= max_pop] or [step]

    def _on_population_combo_changed(self, sender=None, app_data=None, user_data=None):
        _ = sender
        _ = user_data
        try:
            value = int(str(app_data).strip())
        except (ValueError, TypeError):
            return
        self._set_optimization_int_param("optimization_pop_size", value, sync_ui=True)

    def _sync_optimization_population_combo(self) -> None:
        workers = int(getattr(self, "optimization_parallel_workers", 1) or 1)
        n_families = self._optimization_population_family_divisor()
        valid = self._valid_population_sizes(workers, n_families)
        valid_set = set(valid)
        current = int(getattr(self, "optimization_pop_size", valid[0]))
        if current not in valid_set:
            current = min(valid, key=lambda v: abs(v - current))
            self.optimization_pop_size = current
        if dpg.does_item_exist("ui_opt_population"):
            dpg.configure_item("ui_opt_population", items=[str(v) for v in valid])
            dpg.set_value("ui_opt_population", str(current))

    def _set_optimization_evo_family_filter(self, sender=None, app_data=None, user_data=None) -> None:
        _ = sender
        _ = user_data
        selected = str(app_data or "").strip()
        self.optimization_evolution_family_filter = "" if selected == "all" else selected
        self._optimization_evolution_signature = None

    def _sync_optimization_evo_family_filter_combo(self) -> None:
        families = self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        items = ["all"] + [
            ("ideal" if str(f).strip().lower() == "ideal" else str(f).strip().upper())
            for f in families
        ]
        if dpg.does_item_exist("ui_opt_evo_family_filter"):
            dpg.configure_item("ui_opt_evo_family_filter", items=items)
            current = str(getattr(self, "optimization_evolution_family_filter", "") or "")
            if current and current not in items:
                self.optimization_evolution_family_filter = ""
                current = "all"
            dpg.set_value("ui_opt_evo_family_filter", current if current else "all")

    def _sync_optimization_best_individual_rolldown(self) -> None:
        with self.state.lock:
            candidates = list(getattr(self.state, "optimization_best_candidates", []) or [])
        if not candidates:
            for tag in ("ui_opt_best_ind_header", "ui_opt_best_ind_cost", "ui_opt_best_ind_ctrl", "ui_opt_best_ind_mat", "ui_opt_best_ind_metrics"):
                if dpg.does_item_exist(tag):
                    dpg.set_value(tag, "-")
            return

        row = candidates[0]
        cand = dict(row.get("candidate") or {})
        metrics = dict(row.get("metrics") or {})
        fitness = float(row.get("fitness", float("-inf")))
        generation = int(row.get("generation", 0) or 0)
        family = str(cand.get("family", "-") or "-")
        sensor_group = str(cand.get("sensor_group", "-") or "-")
        scenario_id = str(cand.get("scenario_id", "-") or "-")
        ctrl_type = str(cand.get("controller_type", "-") or "-")
        noise_preset = str(cand.get("noise_quality_preset", "-") or "-")

        header = f"family: {family}  ctrl: {ctrl_type}  gen: {generation}  fitness: {fitness:.4f}"
        if dpg.does_item_exist("ui_opt_best_ind_header"):
            dpg.set_value("ui_opt_best_ind_header", header)

        cost_usd = float(metrics.get("manufacturing_cost_usd", 0.0))
        cost_str = f"cost: ${cost_usd:.2f}  noise: {noise_preset}  group: {sensor_group}  scenario: {scenario_id}"
        if dpg.does_item_exist("ui_opt_best_ind_cost"):
            dpg.set_value("ui_opt_best_ind_cost", cost_str)

        ctrl_lines = []
        if ctrl_type.upper() == "PID":
            ctrl_lines += [
                f"kp: {cand.get('pid_kp', '-'):.4g}" if isinstance(cand.get("pid_kp"), float) else f"kp: {cand.get('pid_kp', '-')}",
                f"ki: {cand.get('pid_ki', '-'):.4g}" if isinstance(cand.get("pid_ki"), float) else f"ki: {cand.get('pid_ki', '-')}",
                f"kd: {cand.get('pid_kd', '-'):.4g}" if isinstance(cand.get("pid_kd"), float) else f"kd: {cand.get('pid_kd', '-')}",
            ]
        elif ctrl_type.upper() == "MPC":
            ctrl_lines += [
                f"q: {cand.get('mpc_q', '-'):.4g}" if isinstance(cand.get("mpc_q"), float) else f"q: {cand.get('mpc_q', '-')}",
                f"r: {cand.get('mpc_r', '-'):.4g}" if isinstance(cand.get("mpc_r"), float) else f"r: {cand.get('mpc_r', '-')}",
                f"lf: {cand.get('mpc_lf', '-'):.4g}" if isinstance(cand.get("mpc_lf"), float) else f"lf: {cand.get('mpc_lf', '-')}",
                f"ld: {cand.get('mpc_ld', '-'):.4g}" if isinstance(cand.get("mpc_ld"), float) else f"ld: {cand.get('mpc_ld', '-')}",
                f"horizon: {cand.get('mpc_horizon', '-')}",
            ]
        rate = cand.get("controller_sampling_rate_hz")
        if rate is not None:
            ctrl_lines.append(f"rate: {rate:.1f} Hz" if isinstance(rate, float) else f"rate: {rate} Hz")
        if dpg.does_item_exist("ui_opt_best_ind_ctrl"):
            dpg.set_value("ui_opt_best_ind_ctrl", "  ".join(ctrl_lines) if ctrl_lines else "-")

        mat_parts = []
        profile = cand.get("tip_material_profile")
        if profile is not None:
            mat_parts.append(f"profile: {profile}")
        for key, label in (("young", "E"), ("damping", "d"), ("poisson", "v")):
            val = cand.get(key)
            if val is not None:
                mat_parts.append(f"{label}: {val:.4g}" if isinstance(val, float) else f"{label}: {val}")
        if dpg.does_item_exist("ui_opt_best_ind_mat"):
            dpg.set_value("ui_opt_best_ind_mat", "  ".join(mat_parts) if mat_parts else "-")

        metric_parts = []
        for mkey, mlabel in (
            ("mean_abs_error", "err"),
            ("mean_overshoot", "overshoot"),
            ("smoothness_penalty", "smooth"),
            ("effort_penalty", "effort"),
            ("manufacturing_cost_normalized", "cost_norm"),
        ):
            val = metrics.get(mkey)
            if val is not None:
                metric_parts.append(f"{mlabel}: {val:.4g}" if isinstance(val, float) else f"{mlabel}: {val}")
        if dpg.does_item_exist("ui_opt_best_ind_metrics"):
            dpg.set_value("ui_opt_best_ind_metrics", "  ".join(metric_parts) if metric_parts else "-")

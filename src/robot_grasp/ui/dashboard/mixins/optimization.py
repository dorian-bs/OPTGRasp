import random
import threading
import time
import json
import collections
import subprocess
import sys
import os
import signal
from datetime import datetime
from pathlib import Path

import dearpygui.dearpygui as dpg
import numpy as np

from robot_grasp.config.scenarios import (
    get_scenario,
    list_scenario_labels,
    scenario_id_to_label,
    scenario_label_to_id,
)
from robot_grasp.config.paths import CONTROLLER_CONFIG_DIR
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class UIOptimizationMixin:
    _CONTROLLER_GENE_ORDER = (
        "controller_type",
        "pid_kp",
        "pid_ki",
        "pid_kd",
        "mpc_q",
        "mpc_r",
        "mpc_lf",
        "mpc_ld",
        "mpc_horizon",
        "controller_sampling_rate_hz",
        "controller_input_filter_method",
        "controller_input_filter_alpha",
        "controller_input_filter_beta",
        "controller_input_filter_gamma",
    )

    _CONTROLLER_GENE_LABELS = {
        "controller_type": "Controller Type",
        "pid_kp": "PID Kp",
        "pid_ki": "PID Ki",
        "pid_kd": "PID Kd",
        "mpc_q": "MPC Q",
        "mpc_r": "MPC R",
        "mpc_lf": "MPC L_f",
        "mpc_ld": "MPC L_d",
        "mpc_horizon": "MPC Horizon",
        "controller_sampling_rate_hz": "Sampling Freq (Hz)",
        "controller_input_filter_method": "Input Filter Method",
        "controller_input_filter_alpha": "Input Alpha",
        "controller_input_filter_beta": "Input Beta",
        "controller_input_filter_gamma": "Input Gamma",
    }

    @staticmethod
    def _optimization_fixed_defaults_path():
        return CONTROLLER_CONFIG_DIR / "optimization_fixed_defaults.json"

    def _controller_gene_items(self):
        return [
            (gene, self._CONTROLLER_GENE_LABELS.get(gene, gene))
            for gene in self._CONTROLLER_GENE_ORDER
        ]

    def _load_optimization_fixed_defaults(self):
        defaults = {
            "controller_type": str(ui_defaults.DEFAULT_CONTROLLER_TYPE),
            "pid_kp": float(ui_defaults.DEFAULT_PID_KP),
            "pid_ki": float(ui_defaults.DEFAULT_PID_KI),
            "pid_kd": float(ui_defaults.DEFAULT_PID_KD),
            "mpc_q": float(ui_defaults.DEFAULT_MPC_Q),
            "mpc_r": float(ui_defaults.DEFAULT_MPC_R),
            "mpc_lf": float(ui_defaults.DEFAULT_MPC_LF),
            "mpc_ld": float(ui_defaults.DEFAULT_MPC_LD),
            "mpc_horizon": int(ui_defaults.DEFAULT_MPC_HORIZON),
            "controller_sampling_rate_hz": float(ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ),
            "controller_input_filter_method": str(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")),
            "controller_input_filter_alpha": float(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA),
            "controller_input_filter_beta": float(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10)),
            "controller_input_filter_gamma": float(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01)),
        }

        path = self._optimization_fixed_defaults_path()
        if not path.exists():
            return defaults

        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return defaults

        if not isinstance(data, dict):
            return defaults

        merged = dict(defaults)
        for key in merged.keys():
            if key not in data:
                continue
            value = data.get(key)
            if key in {"controller_type"}:
                merged[key] = str(value)
            elif key in {"controller_input_filter_method"}:
                merged[key] = str(ui_defaults.canonical_input_filter_method(value))
            elif key in {"mpc_horizon"}:
                try:
                    merged[key] = int(value)
                except (TypeError, ValueError):
                    pass
            elif key in {"controller_input_filter_enabled"}:
                merged[key] = bool(value)
            else:
                try:
                    merged[key] = float(value)
                except (TypeError, ValueError):
                    pass
        return merged
    def _optimization_preferences_payload(self):
        return {
            "optimization_sensor_groups_text": str(getattr(self, "optimization_sensor_groups_text", "") or ""),
            "optimization_link_selected_tips": bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))),
            "optimization_sensor_families_text": str(getattr(self, "optimization_sensor_families_text", "") or ""),
            "optimization_scenarios_text": str(getattr(self, "optimization_scenarios_text", "") or ""),
            "optimization_pop_size": int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            "optimization_generations": int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)),
            "optimization_eval_duration_s": float(getattr(self, "optimization_eval_duration_s", ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S)),
            "optimization_mutation_std_ratio": float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)),
            "optimization_elite_count": int(getattr(self, "optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)),
            "optimization_young_min": float(getattr(self, "optimization_young_min", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_young_max": float(getattr(self, "optimization_young_max", ui_defaults.OPT_YOUNG_MAX)),
            "optimization_damping_min": float(getattr(self, "optimization_damping_min", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_damping_max": float(getattr(self, "optimization_damping_max", ui_defaults.OPT_DAMPING_MAX)),
            "optimization_poisson_min": float(getattr(self, "optimization_poisson_min", ui_defaults.OPT_POISSON_MIN)),
            "optimization_poisson_max": float(getattr(self, "optimization_poisson_max", ui_defaults.OPT_POISSON_MAX)),
            "optimization_coevolve_material": bool(getattr(self, "optimization_coevolve_material", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True))),
            "optimization_material_mode": str(getattr(self, "optimization_material_mode", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_MODE", "continuous")) or "continuous"),
            "optimization_material_backend_body_type": str(self._selected_optimization_material_body_type()),
            "optimization_material_presets_text": str(getattr(self, "optimization_material_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch")) or ""),
            "optimization_object_material_presets_text": str(getattr(self, "optimization_object_material_presets_text", ", ".join([str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))])) or ""),
            "optimization_material_fixed_family": str(getattr(self, "optimization_material_fixed_family", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE) or sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE),
            "optimization_material_fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_material_fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_material_fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
            "optimization_coevolve_controller": bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)),
            "optimization_controller_genes_text": str(getattr(self, "optimization_controller_genes_text", "") or ""),
            "optimization_use_current_values_for_fixed": bool(getattr(self, "optimization_use_current_values_for_fixed", True)),
            "optimization_controller_types_text": str(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)),
            "optimization_input_filter_methods_text": str(getattr(self, "optimization_input_filter_methods_text", ", ".join([str(ui_defaults.canonical_input_filter_method(v)) for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg")))])) or ""),
            "optimization_pid_kp_min": float(getattr(self, "optimization_pid_kp_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MIN)),
            "optimization_pid_kp_max": float(getattr(self, "optimization_pid_kp_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MAX)),
            "optimization_pid_ki_min": float(getattr(self, "optimization_pid_ki_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MIN)),
            "optimization_pid_ki_max": float(getattr(self, "optimization_pid_ki_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MAX)),
            "optimization_pid_kd_min": float(getattr(self, "optimization_pid_kd_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MIN)),
            "optimization_pid_kd_max": float(getattr(self, "optimization_pid_kd_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MAX)),
            "optimization_mpc_q_min": float(getattr(self, "optimization_mpc_q_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN)),
            "optimization_mpc_q_max": float(getattr(self, "optimization_mpc_q_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX)),
            "optimization_mpc_r_min": float(getattr(self, "optimization_mpc_r_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MIN)),
            "optimization_mpc_r_max": float(getattr(self, "optimization_mpc_r_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MAX)),
            "optimization_mpc_lf_min": float(getattr(self, "optimization_mpc_lf_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MIN)),
            "optimization_mpc_lf_max": float(getattr(self, "optimization_mpc_lf_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MAX)),
            "optimization_mpc_ld_min": float(getattr(self, "optimization_mpc_ld_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MIN)),
            "optimization_mpc_ld_max": float(getattr(self, "optimization_mpc_ld_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MAX)),
            "optimization_mpc_horizon_min": int(getattr(self, "optimization_mpc_horizon_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN)),
            "optimization_mpc_horizon_max": int(getattr(self, "optimization_mpc_horizon_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX)),
            "optimization_ctrl_rate_min_hz": float(getattr(self, "optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ)),
            "optimization_ctrl_rate_max_hz": float(getattr(self, "optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ)),
            "optimization_input_alpha_min": float(getattr(self, "optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN)),
            "optimization_input_alpha_max": float(getattr(self, "optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX)),
            "optimization_input_beta_min": float(getattr(self, "optimization_input_beta_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MIN", 0.0))),
            "optimization_input_beta_max": float(getattr(self, "optimization_input_beta_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MAX", 1.0))),
            "optimization_input_gamma_min": float(getattr(self, "optimization_input_gamma_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN", 0.0))),
            "optimization_input_gamma_max": float(getattr(self, "optimization_input_gamma_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX", 1.0))),
            "optimization_result_name": str(getattr(self, "optimization_result_name", "") or ""),
            "optimization_run_headless": bool(getattr(self, "optimization_run_headless", False)),
            "optimization_evolution_use_moving_average": bool(getattr(self, "optimization_evolution_use_moving_average", False)),
            "optimization_runtime_speed_scale": float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
            "optimization_sensor_model_strict_mode": bool(getattr(self, "optimization_sensor_model_strict_mode", True)),
            "optimization_use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
            "optimization_algorithm": str(getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite")) or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite")),
            "optimization_cma_step_scale": float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
            "optimization_cma_mean_lr": float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
            "optimization_cma_cov_lr": float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
            "optimization_cma_elite_frac": float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
            "optimization_cma_cov_reg": float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
            "optimization_cma_category_mutation_prob": float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
            "optimization_fitness_error_weight": float(getattr(self, "optimization_fitness_error_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT", 1.0))),
            "optimization_fitness_ideal_input_similarity_weight": float(getattr(self, "optimization_fitness_ideal_input_similarity_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT", 0.35))),
            "optimization_fitness_overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            "optimization_fitness_stability_weight": float(getattr(self, "optimization_fitness_stability_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT", 0.20))),
            "optimization_fitness_command_effort_weight": float(getattr(self, "optimization_fitness_command_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT", 0.05))),
            "optimization_fitness_warmup_ratio": float(getattr(self, "optimization_fitness_warmup_ratio", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_RATIO", 0.30))),
            "optimization_fitness_warmup_cap_s": float(getattr(self, "optimization_fitness_warmup_cap_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_CAP_S", 0.35))),
        }

    def _optimization_current_run_params_text(self):
        params = dict(getattr(self, "optimization_current_run_params", {}) or {})
        if not params:
            return "run parameters will appear after Start (non-headless)"
        try:
            return json.dumps(params, indent=2, sort_keys=True)
        except (TypeError, ValueError):
            return str(params)

    def _optimization_current_run_params_basic_text(self):
        params = dict(getattr(self, "optimization_current_run_params", {}) or {})
        if not params:
            return "run parameters will appear after Start (non-headless)"

        selected_tips = params.get("optimization_sensor_groups_text", "")
        sensor_families = params.get("optimization_sensor_families_text", "")
        scenarios = params.get("optimization_scenarios_text", "")
        lines = [
            f"XML: {params.get('xml_file', '')}",
            f"Headless: {bool(params.get('headless', False))}",
            f"Strict Sensor Models: {bool(params.get('optimization_sensor_model_strict_mode', True))}",
            f"Controller: {params.get('controller_type', '')}",
            f"Algorithm: {str(params.get('optimization_algorithm', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_ALGORITHM', 'ga_elite')))}",
            f"Population / Generations: {int(params.get('optimization_pop_size', ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))} / {int(params.get('optimization_generations', ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS))}",
            "Eval Duration (sim s): auto (derived from selected scenario end-times)",
            f"Speed Scale: x{float(params.get('optimization_runtime_speed_scale', ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)):.2f}",
            f"Fitness Measurement: {'noisy' if bool(params.get('optimization_use_noisy_measurement', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT', True))) else 'ideal'}",
            (
                "Fitness Weights (error, ideal-input, overshoot, stability, effort): "
                f"({float(params.get('optimization_fitness_error_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT', 1.0))):.3f}, "
                f"{float(params.get('optimization_fitness_ideal_input_similarity_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT', 0.35))):.3f}, "
                f"{float(params.get('optimization_fitness_overshoot_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT', 0.60))):.3f}, "
                f"{float(params.get('optimization_fitness_stability_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT', 0.20))):.3f}, "
                f"{float(params.get('optimization_fitness_command_effort_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT', 0.05))):.3f})"
            ),
            f"Warmup (ratio, cap s): ({float(params.get('optimization_fitness_warmup_ratio', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_WARMUP_RATIO', 0.30))):.3f}, {float(params.get('optimization_fitness_warmup_cap_s', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_WARMUP_CAP_S', 0.35))):.3f})",
            f"Selected Tips: {selected_tips if str(selected_tips).strip() else 'auto (all tips)'}",
            f"Sensor Families: {sensor_families if str(sensor_families).strip() else 'default'}",
            f"Scenarios: {scenarios if str(scenarios).strip() else 'active scenario'}",
            f"Material Coevolution: {bool(params.get('optimization_coevolve_material', True))}",
            f"Material Body Backend: {str(params.get('optimization_material_backend_body_type', sensor_defaults.DEFAULT_TIP_BODY_TYPE))}",
            f"Controller Coevolution: {bool(params.get('optimization_coevolve_controller', True))}",
        ]
        return "\n".join(lines)

    def _sync_optimization_current_run_params_ui(self):
        basic_text = self._optimization_current_run_params_basic_text()
        advanced_text = self._optimization_current_run_params_text()

        if dpg.does_item_exist("ui_opt_current_run_params_basic"):
            dpg.set_value("ui_opt_current_run_params_basic", basic_text)
        if dpg.does_item_exist("ui_opt_current_run_params_advanced"):
            dpg.set_value("ui_opt_current_run_params_advanced", advanced_text)

    def _capture_optimization_current_run_params(self, *, headless):
        params = self._optimization_preferences_payload()
        params["headless"] = bool(headless)
        with self.state.lock:
            params["xml_file"] = str(getattr(self.state, "xml_file", ui_defaults.DEFAULT_XML_FILE) or ui_defaults.DEFAULT_XML_FILE)
            params["controller_type"] = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            params["target_force"] = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
        self.optimization_current_run_params = params
        self._sync_optimization_current_run_params_ui()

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

    def _save_optimization_preferences(self):
        if hasattr(self.state, "save_optimization_preferences"):
            self.state.save_optimization_preferences(self._optimization_preferences_payload())

    def _request_worker_reset(self):
        """Reset runtime buffers from worker thread without touching DearPyGui APIs."""
        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "torque_data", {}).values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "tactile_data", {}).values():
                deque_buf.clear()
            self.state.debug_info = {}
            self.state.mode = "run"
            self.state.preserve_camera_on_reset = True
            self.state.reset_flag = True
        reset_event = getattr(self.state, "optimization_runtime_reset_event", None)
        if isinstance(reset_event, threading.Event):
            reset_event.clear()
        debug_event = getattr(self.state, "optimization_debug_update_event", None)
        if isinstance(debug_event, threading.Event):
            debug_event.clear()

    def _set_optimization_param(self, sender, app_data, user_data):
        field = str(user_data or "").strip()
        if not field:
            return

        range_pair_specs = {
            "optimization_mpc_q_range": {
                "min_field": "optimization_mpc_q_min",
                "max_field": "optimization_mpc_q_max",
                "min_tag": "ui_opt_mpc_q_min",
                "max_tag": "ui_opt_mpc_q_max",
                "range_tag": "ui_opt_mpc_q_range",
                "hard_lo": float(getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8)),
                "hard_hi": float(getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9)),
                "as_int": False,
            },
            "optimization_mpc_r_range": {
                "min_field": "optimization_mpc_r_min",
                "max_field": "optimization_mpc_r_max",
                "min_tag": "ui_opt_mpc_r_min",
                "max_tag": "ui_opt_mpc_r_max",
                "range_tag": "ui_opt_mpc_r_range",
                "hard_lo": float(getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8)),
                "hard_hi": float(getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9)),
                "as_int": False,
            },
            "optimization_mpc_lf_range": {
                "min_field": "optimization_mpc_lf_min",
                "max_field": "optimization_mpc_lf_max",
                "min_tag": "ui_opt_mpc_lf_min",
                "max_tag": "ui_opt_mpc_lf_max",
                "range_tag": "ui_opt_mpc_lf_range",
                "hard_lo": float(getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0)),
                "hard_hi": float(getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4)),
                "as_int": False,
            },
            "optimization_mpc_ld_range": {
                "min_field": "optimization_mpc_ld_min",
                "max_field": "optimization_mpc_ld_max",
                "min_tag": "ui_opt_mpc_ld_min",
                "max_tag": "ui_opt_mpc_ld_max",
                "range_tag": "ui_opt_mpc_ld_range",
                "hard_lo": float(getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0)),
                "hard_hi": float(getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3)),
                "as_int": False,
            },
            "optimization_mpc_horizon_range": {
                "min_field": "optimization_mpc_horizon_min",
                "max_field": "optimization_mpc_horizon_max",
                "min_tag": "ui_opt_mpc_horizon_min",
                "max_tag": "ui_opt_mpc_horizon_max",
                "range_tag": "ui_opt_mpc_horizon_range",
                "hard_lo": int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                "hard_hi": int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
                "as_int": True,
            },
        }

        if field in range_pair_specs:
            spec = dict(range_pair_specs[field])
            try:
                vals = list(app_data or [])
            except Exception:
                vals = []
            if len(vals) < 2:
                lo_v = getattr(self, spec["min_field"], spec["hard_lo"])
                hi_v = getattr(self, spec["max_field"], spec["hard_hi"])
            else:
                lo_v = vals[0]
                hi_v = vals[1]

            if bool(spec.get("as_int", False)):
                lo_i = int(np.clip(int(lo_v), int(spec["hard_lo"]), int(spec["hard_hi"])))
                hi_i = int(np.clip(int(hi_v), int(spec["hard_lo"]), int(spec["hard_hi"])))
                lo_i, hi_i = sorted((lo_i, hi_i))
                setattr(self, spec["min_field"], lo_i)
                setattr(self, spec["max_field"], hi_i)
                if dpg.does_item_exist(spec["min_tag"]):
                    dpg.set_value(spec["min_tag"], int(lo_i))
                if dpg.does_item_exist(spec["max_tag"]):
                    dpg.set_value(spec["max_tag"], int(hi_i))
                if dpg.does_item_exist(spec["range_tag"]):
                    dpg.set_value(spec["range_tag"], [int(lo_i), int(hi_i)])
            else:
                lo_f = float(np.clip(float(lo_v), float(spec["hard_lo"]), float(spec["hard_hi"])))
                hi_f = float(np.clip(float(hi_v), float(spec["hard_lo"]), float(spec["hard_hi"])))
                lo_f, hi_f = sorted((lo_f, hi_f))
                setattr(self, spec["min_field"], lo_f)
                setattr(self, spec["max_field"], hi_f)
                if dpg.does_item_exist(spec["min_tag"]):
                    dpg.set_value(spec["min_tag"], float(lo_f))
                if dpg.does_item_exist(spec["max_tag"]):
                    dpg.set_value(spec["max_tag"], float(hi_f))
                if dpg.does_item_exist(spec["range_tag"]):
                    dpg.set_value(spec["range_tag"], [float(lo_f), float(hi_f)])

            self._save_optimization_preferences()
            return

        if field in {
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
        }:
            setattr(self, field, str(app_data or "").strip())
            if field == "optimization_input_filter_methods_text":
                selected_methods = self._selected_input_filter_methods(getattr(self, "optimization_input_filter_methods_text", ""))
                self.optimization_input_filter_methods_text = ", ".join(selected_methods)
                if dpg.does_item_exist("ui_opt_input_filter_methods"):
                    dpg.set_value("ui_opt_input_filter_methods", str((selected_methods or [getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")])[0]))
            if field == "optimization_material_backend_body_type":
                self.optimization_material_backend_body_type = self._selected_optimization_material_body_type()
                self._sync_optimization_material_profile_controls()
            if field == "optimization_algorithm":
                self.optimization_algorithm = self._selected_optimization_algorithm(getattr(self, "optimization_algorithm", ""))
                if dpg.does_item_exist("ui_opt_algorithm"):
                    dpg.set_value("ui_opt_algorithm", self.optimization_algorithm)
                self._sync_optimization_section_visibility()
            if field in {"optimization_material_mode", "optimization_controller_types_text"}:
                self._sync_optimization_section_visibility()
            if field in {"optimization_controller_types_text", "optimization_input_filter_methods_text"}:
                self._sync_optimization_evolution_plot_series()
            self._save_optimization_preferences()
            return

        if field in {"optimization_link_selected_tips", "optimization_coevolve_material", "optimization_coevolve_controller", "optimization_use_current_values_for_fixed", "optimization_run_headless", "optimization_evolution_use_moving_average", "optimization_sensor_model_strict_mode", "optimization_use_noisy_measurement"}:
            if field == "optimization_coevolve_material":
                self.optimization_coevolve_material = bool(app_data)
            elif field == "optimization_link_selected_tips":
                self.optimization_link_selected_tips = bool(app_data)
            elif field == "optimization_coevolve_controller":
                self.optimization_coevolve_controller = bool(app_data)
            elif field == "optimization_use_current_values_for_fixed":
                self.optimization_use_current_values_for_fixed = bool(app_data)
            elif field == "optimization_run_headless":
                self.optimization_run_headless = bool(app_data)
            elif field == "optimization_evolution_use_moving_average":
                self.optimization_evolution_use_moving_average = bool(app_data)
            elif field == "optimization_sensor_model_strict_mode":
                self.optimization_sensor_model_strict_mode = bool(app_data)
            elif field == "optimization_use_noisy_measurement":
                self.optimization_use_noisy_measurement = bool(app_data)
            if field in {"optimization_coevolve_material", "optimization_coevolve_controller"}:
                self._sync_optimization_section_visibility()
            if field == "optimization_evolution_use_moving_average":
                self._sync_optimization_evolution_plot_series()
            self._save_optimization_preferences()
            return

        if field in {
            "optimization_pop_size",
            "optimization_generations",
            "optimization_elite_count",
            "optimization_mpc_horizon_min",
            "optimization_mpc_horizon_max",
        }:
            try:
                value = int(app_data)
            except (TypeError, ValueError):
                value = int(getattr(self, field, 0))

            if field == "optimization_pop_size":
                value = int(np.clip(value, ui_defaults.OPTIMIZATION_POPULATION_SIZE_MIN, ui_defaults.OPTIMIZATION_POPULATION_SIZE_MAX))
            elif field == "optimization_generations":
                value = int(np.clip(value, ui_defaults.OPTIMIZATION_GENERATIONS_MIN, ui_defaults.OPTIMIZATION_GENERATIONS_MAX))
            elif field == "optimization_mpc_horizon_min":
                value = int(np.clip(
                    value,
                    int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                    int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
                ))
            elif field == "optimization_mpc_horizon_max":
                value = int(np.clip(
                    value,
                    int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                    int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
                ))
            else:
                pop_size = int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))
                value = int(np.clip(value, ui_defaults.OPTIMIZATION_ELITE_COUNT_MIN, max(ui_defaults.OPTIMIZATION_ELITE_COUNT_MIN, pop_size)))

            setattr(self, field, value)
            if field == "optimization_pop_size" and bool(getattr(self, "optimization_evolution_use_moving_average", False)):
                self._sync_optimization_evolution_plot_series()
            if field in {"optimization_mpc_horizon_min", "optimization_mpc_horizon_max"} and dpg.does_item_exist("ui_opt_mpc_horizon_range"):
                lo_i = int(getattr(self, "optimization_mpc_horizon_min", value))
                hi_i = int(getattr(self, "optimization_mpc_horizon_max", value))
                dpg.set_value("ui_opt_mpc_horizon_range", [int(min(lo_i, hi_i)), int(max(lo_i, hi_i))])
            self._save_optimization_preferences()
            return

        try:
            value = float(app_data)
        except (TypeError, ValueError):
            value = float(getattr(self, field, 0.0))

        bounds = {
            "optimization_eval_duration_s": (ui_defaults.OPTIMIZATION_EVAL_DURATION_MIN_S, ui_defaults.OPTIMIZATION_EVAL_DURATION_MAX_S),
            "optimization_mutation_std_ratio": (ui_defaults.OPTIMIZATION_MUTATION_STD_RATIO_MIN, ui_defaults.OPTIMIZATION_MUTATION_STD_RATIO_MAX),
            "optimization_young_min": (ui_defaults.OPT_YOUNG_MIN, ui_defaults.OPT_YOUNG_MAX),
            "optimization_young_max": (ui_defaults.OPT_YOUNG_MIN, ui_defaults.OPT_YOUNG_MAX),
            "optimization_damping_min": (ui_defaults.OPT_DAMPING_MIN, ui_defaults.OPT_DAMPING_MAX),
            "optimization_damping_max": (ui_defaults.OPT_DAMPING_MIN, ui_defaults.OPT_DAMPING_MAX),
            "optimization_poisson_min": (ui_defaults.OPT_POISSON_MIN, ui_defaults.OPT_POISSON_MAX),
            "optimization_poisson_max": (ui_defaults.OPT_POISSON_MIN, ui_defaults.OPT_POISSON_MAX),
            "optimization_material_fixed_young": (ui_defaults.OPT_YOUNG_MIN, ui_defaults.OPT_YOUNG_MAX),
            "optimization_material_fixed_damping": (ui_defaults.OPT_DAMPING_MIN, ui_defaults.OPT_DAMPING_MAX),
            "optimization_material_fixed_poisson": (ui_defaults.OPT_POISSON_MIN, ui_defaults.OPT_POISSON_MAX),
            "optimization_pid_kp_min": (
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6),
            ),
            "optimization_pid_kp_max": (
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6),
            ),
            "optimization_pid_ki_min": (
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6),
            ),
            "optimization_pid_ki_max": (
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6),
            ),
            "optimization_pid_kd_min": (
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6),
            ),
            "optimization_pid_kd_max": (
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6),
            ),
            "optimization_mpc_q_min": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9),
            ),
            "optimization_mpc_q_max": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9),
            ),
            "optimization_mpc_r_min": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9),
            ),
            "optimization_mpc_r_max": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9),
            ),
            "optimization_mpc_lf_min": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4),
            ),
            "optimization_mpc_lf_max": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4),
            ),
            "optimization_mpc_ld_min": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3),
            ),
            "optimization_mpc_ld_max": (
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3),
            ),
            "optimization_ctrl_rate_min_hz": (
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1),
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0),
            ),
            "optimization_ctrl_rate_max_hz": (
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1),
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0),
            ),
            "optimization_input_alpha_min": (
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0),
            ),
            "optimization_input_alpha_max": (
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0),
            ),
            "optimization_input_beta_min": (
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0),
            ),
            "optimization_input_beta_max": (
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0),
            ),
            "optimization_input_gamma_min": (
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0),
            ),
            "optimization_input_gamma_max": (
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0),
            ),
            "optimization_runtime_speed_scale": (
                ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
                ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
            ),
            "optimization_cma_step_scale": (
                getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MIN", 0.05),
                getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MAX", 3.0),
            ),
            "optimization_cma_mean_lr": (
                getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MIN", 0.05),
                getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MAX", 1.0),
            ),
            "optimization_cma_cov_lr": (
                getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MIN", 0.01),
                getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MAX", 1.0),
            ),
            "optimization_cma_elite_frac": (
                getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MIN", 0.05),
                getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MAX", 0.9),
            ),
            "optimization_cma_cov_reg": (
                getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MAX", 1e-2),
            ),
            "optimization_cma_category_mutation_prob": (
                getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX", 1.0),
            ),
            "optimization_fitness_error_weight": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_ERROR_WEIGHT_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_ERROR_WEIGHT_MAX", 10.0),
            ),
            "optimization_fitness_ideal_input_similarity_weight": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MAX", 10.0),
            ),
            "optimization_fitness_overshoot_weight": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX", 10.0),
            ),
            "optimization_fitness_stability_weight": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MAX", 10.0),
            ),
            "optimization_fitness_command_effort_weight": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MAX", 5.0),
            ),
            "optimization_fitness_warmup_ratio": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_RATIO_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_RATIO_MAX", 1.0),
            ),
            "optimization_fitness_warmup_cap_s": (
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_CAP_S_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_CAP_S_MAX", 5.0),
            ),
        }
        lo, hi = bounds.get(field, (-1e12, 1e12))
        value = float(np.clip(value, lo, hi))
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
        if field in mpc_range_pairs:
            lo_field, hi_field, range_tag = mpc_range_pairs[field]
            if dpg.does_item_exist(range_tag):
                lo_v = float(getattr(self, lo_field, 0.0))
                hi_v = float(getattr(self, hi_field, 0.0))
                dpg.set_value(range_tag, [float(min(lo_v, hi_v)), float(max(lo_v, hi_v))])
        self._save_optimization_preferences()

    @staticmethod
    def _split_csv_tokens(raw_text):
        text = str(raw_text or "")
        return [tok.strip() for tok in text.split(",") if tok.strip()]

    @staticmethod
    def _normalize_tip_text_tokens(raw_text):
        text = str(raw_text or "").replace(";", ",").replace("+", ",")
        return [tok.strip() for tok in text.split(",") if tok.strip()]

    def _parse_sensor_groups(self, raw_text):
        selected_tips = self._parse_selected_tip_sensors(raw_text)
        if not selected_tips:
            return []
        if bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))):
            return [selected_tips]
        return [[tip] for tip in selected_tips]

    def _parse_selected_tip_sensors(self, raw_text, available_tip_sensors=None):
        tokens = self._normalize_tip_text_tokens(raw_text)
        if available_tip_sensors is None:
            available_tip_sensors = self._tip_sensors_for_current_xml()
        available = [str(v) for v in list(available_tip_sensors or []) if str(v)]
        available_set = set(available)
        selected = [tok for tok in tokens if tok in available_set]
        if not selected:
            return list(available)
        return sorted(set(selected), key=lambda name: available.index(name) if name in available_set else 10**9)

    def _optimization_tip_sensor_options(self):
        return self._tip_sensors_for_current_xml()

    def _expand_sensor_group_with_synced_peers(self, sensor_group):
        return sorted(set([str(name).strip() for name in list(sensor_group or []) if str(name).strip()]))

    def _selected_scenario_ids_from_text_no_default(self, raw_text):
        tokens = self._split_csv_tokens(raw_text)
        valid_labels = set(list_scenario_labels())
        normalized = []
        for tok in tokens:
            token = str(tok).strip()
            if not token:
                continue
            if token in valid_labels:
                scenario_id = scenario_label_to_id(token)
            else:
                scenario_id = token
            label = scenario_id_to_label(scenario_id)
            normalized.append(scenario_label_to_id(label))
        return sorted(set(normalized))

    def _sync_optimization_search_space_checkboxes(self):
        self._sync_optimization_material_profile_controls()

        tip_options = self._optimization_tip_sensor_options()
        selected_tips = set(self._parse_selected_tip_sensors(getattr(self, "optimization_sensor_groups_text", ""), tip_options))

        for spec, tag in dict(getattr(self, "optimization_sensor_group_checkbox_tags", {}) or {}).items():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, str(spec) in selected_tips)

        if dpg.does_item_exist("ui_opt_link_selected_tips"):
            dpg.set_value("ui_opt_link_selected_tips", bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))))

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

        selected_families = set(self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", "")))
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

    def _selected_optimization_material_body_type(self):
        raw = getattr(self, "optimization_material_backend_body_type", sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        return self._normalize_tip_body_type(raw)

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

    def _set_optimization_selector_checkbox(self, sender, app_data, user_data):
        payload = dict(user_data or {}) if isinstance(user_data, dict) else {}
        kind = str(payload.get("kind", "")).strip().lower()
        value = str(payload.get("value", "")).strip()
        checked = bool(app_data)

        if not kind or not value:
            return

        if kind == "tip_sensor":
            tip_options = self._optimization_tip_sensor_options()
            selected_specs = set(self._parse_selected_tip_sensors(getattr(self, "optimization_sensor_groups_text", ""), tip_options))
            if checked:
                selected_specs.add(value)
            else:
                selected_specs.discard(value)
            ordered_specs = [name for name in tip_options if str(name) in selected_specs]
            self.optimization_sensor_groups_text = ", ".join([spec for spec in ordered_specs if spec])
            self._save_optimization_preferences()
            return

        if kind == "sensor_family":
            selected = set(self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", "")))
            family_name = "ideal" if value.lower() == "ideal" else value.upper()
            if checked:
                selected.add(family_name)
            else:
                selected.discard(family_name)
            preferred_order = [
                ("ideal" if str(family).strip().lower() == "ideal" else str(family).strip().upper())
                for family in self._sensor_family_items()
            ]
            ordered = [name for name in preferred_order if name in selected]
            self.optimization_sensor_families_text = ", ".join(ordered)
            self._save_optimization_preferences()
            return

        if kind == "material_preset":
            selected = set(self._selected_material_presets(getattr(self, "optimization_material_presets_text", "")))
            preset_name = sensor_defaults.canonical_tip_material_profile(value)
            if checked:
                selected.add(preset_name)
            else:
                selected.discard(preset_name)
            preferred_order = [str(v) for v in list(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))]
            ordered = [name for name in preferred_order if name in selected]
            self.optimization_material_presets_text = ", ".join(ordered)
            if not getattr(self, "optimization_material_fixed_family", "") and ordered:
                self.optimization_material_fixed_family = ordered[0]
            self._save_optimization_preferences()
            return

        if kind == "object_material_preset":
            selected = set(self._selected_object_material_presets(getattr(self, "optimization_object_material_presets_text", "")))
            preset_name = ui_defaults.canonical_object_material_preset(value)
            if checked:
                selected.add(preset_name)
            else:
                selected.discard(preset_name)
            preferred_order = [str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))]
            ordered = [name for name in preferred_order if name in selected]
            self.optimization_object_material_presets_text = ", ".join(ordered)
            self._save_optimization_preferences()
            return

        if kind == "controller_type":
            selected = set(self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)))
            controller_type = str(value).strip().upper()
            if checked:
                selected.add(controller_type)
            else:
                selected.discard(controller_type)
            preferred_order = [str(v).upper() for v in ui_defaults.CONTROLLER_TYPE_ITEMS]
            ordered = [name for name in preferred_order if name in selected]
            self.optimization_controller_types_text = ", ".join(ordered)
            self._sync_optimization_evolution_plot_series()
            self._save_optimization_preferences()
            return

        if kind == "scenario":
            selected = set(self._selected_scenario_ids_from_text_no_default(getattr(self, "optimization_scenarios_text", "")))
            if checked:
                selected.add(value)
            else:
                selected.discard(value)
            labels = [scenario_id_to_label(scenario_id) for scenario_id in sorted(selected)]
            self.optimization_scenarios_text = ", ".join(labels)
            self._save_optimization_preferences()
            return

    def _set_optimization_controller_gene_checkbox(self, sender, app_data, user_data):
        gene = str(user_data or "").strip()
        if not gene:
            return
        selected = set(self._selected_gene_set(getattr(self, "optimization_controller_genes_text", "")))
        if bool(app_data):
            selected.add(gene)
        else:
            selected.discard(gene)

        ordered = [g for g in self._CONTROLLER_GENE_ORDER if g in selected]
        self.optimization_controller_genes_text = ",".join(ordered)
        self._save_optimization_preferences()

    def _tip_sensors_for_current_xml(self):
        with self.state.lock:
            sensor_names = list(getattr(self.state, "tactile_channels", []))
            xml_rel = str(getattr(self.state, "xml_file", "") or "")

        if not sensor_names:
            sensor_names = list(self._normalize_sensor_overrides_for_xml(xml_rel, reset_values=False))

        tip_sensors = [s for s in sensor_names if self._is_tactile_tip_sensor_name(s)]
        return sorted(set(tip_sensors))

    def _selected_scenario_ids(self, raw_text):
        tokens = self._split_csv_tokens(raw_text)
        valid_labels = set(list_scenario_labels())
        scenario_ids = []
        for tok in tokens:
            if tok in valid_labels:
                scenario_ids.append(scenario_label_to_id(tok))
            else:
                scenario_ids.append(str(tok))

        if not scenario_ids:
            with self.state.lock:
                scenario_ids = [str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID))]

        normalized = []
        for scenario_id in scenario_ids:
            label = scenario_id_to_label(scenario_id)
            normalized.append(scenario_label_to_id(label))
        return sorted(set(normalized))

    def _selected_sensor_families(self, raw_text):
        tokens = self._split_csv_tokens(raw_text)
        if not tokens:
            return ["ideal"]

        families = []
        for token in tokens:
            fam = str(token).strip().upper()
            if fam == "IDEAL":
                families.append("ideal")
            elif fam:
                families.append(fam)
        return sorted(set(families))

    @staticmethod
    def _selected_material_presets(raw_text):
        tokens = UIOptimizationMixin._split_csv_tokens(raw_text)
        allowed = set(sensor_defaults.TIP_MATERIAL_PROFILE_OPTIONS)
        selected = []
        for token in tokens:
            profile = sensor_defaults.canonical_tip_material_profile(token)
            if profile in allowed:
                selected.append(profile)
        if not selected:
            selected = [sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE]
        return sorted(set(selected))

    @staticmethod
    def _selected_object_material_presets(raw_text):
        tokens = UIOptimizationMixin._split_csv_tokens(raw_text)
        preferred_order = [str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))]
        allowed = set(preferred_order)
        chosen = []
        for token in tokens:
            preset = ui_defaults.canonical_object_material_preset(token)
            if preset in allowed:
                chosen.append(preset)
        if not chosen:
            return list(preferred_order)
        return [name for name in preferred_order if name in set(chosen)]

    @staticmethod
    def _selected_controller_types(raw_text):
        tokens = [str(tok).strip().upper() for tok in UIOptimizationMixin._split_csv_tokens(raw_text)]
        allowed = {str(v).upper() for v in ui_defaults.CONTROLLER_TYPES}
        chosen = []
        for tok in tokens:
            if tok in allowed:
                chosen.append(tok)
        if not chosen:
            chosen = [str(ui_defaults.DEFAULT_CONTROLLER_TYPE).upper()]
        return sorted(set(chosen))

    @staticmethod
    def _selected_input_filter_methods(raw_text):
        tokens = [
            str(ui_defaults.canonical_input_filter_method(tok))
            for tok in UIOptimizationMixin._split_csv_tokens(raw_text)
        ]
        preferred_order = [
            str(ui_defaults.canonical_input_filter_method(v))
            for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg")))
        ]
        allowed = set(preferred_order)
        chosen = [tok for tok in tokens if tok in allowed]
        if not chosen:
            return list(preferred_order)
        return [method for method in preferred_order if method in set(chosen)]

    @staticmethod
    def _selected_control_modes(raw_text):
        tokens = [str(tok).strip().title() for tok in UIOptimizationMixin._split_csv_tokens(raw_text)]
        allowed = set(ui_defaults.CONTROL_MODES)
        chosen = []
        for tok in tokens:
            if tok in allowed:
                chosen.append(tok)
        if not chosen:
            chosen = [str(ui_defaults.DEFAULT_CONTROL_MODE)]
        return sorted(set(chosen))

    @staticmethod
    def _selected_gene_set(raw_text):
        return {str(tok).strip() for tok in UIOptimizationMixin._split_csv_tokens(raw_text) if str(tok).strip()}

    @staticmethod
    def _selected_material_mode(raw_text):
        mode = str(raw_text or "continuous").strip().lower()
        return "preset_subset" if mode == "preset_subset" else "continuous"

    @staticmethod
    def _selected_optimization_algorithm(raw_text):
        algo = str(raw_text or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite")).strip().lower()
        valid = set(getattr(ui_defaults, "OPTIMIZATION_ALGORITHM_ITEMS", ("ga_elite", "cmaes_cov")))
        if algo in valid:
            return algo
        return str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite"))

    @staticmethod
    def _clip_range(lo, hi, hard_lo, hard_hi):
        clipped_lo = float(np.clip(float(lo), hard_lo, hard_hi))
        clipped_hi = float(np.clip(float(hi), hard_lo, hard_hi))
        if clipped_hi < clipped_lo:
            clipped_lo, clipped_hi = clipped_hi, clipped_lo
        return clipped_lo, clipped_hi

    @staticmethod
    def _sample_uniform(rng, lo, hi):
        return float(rng.uniform(float(lo), float(hi)))

    @staticmethod
    def _normalize_to_unit(value, lo, hi):
        lo_v = float(lo)
        hi_v = float(hi)
        if hi_v <= lo_v:
            return 0.0
        try:
            raw = float(value)
        except (TypeError, ValueError):
            return 0.0
        return float(np.clip((raw - lo_v) / (hi_v - lo_v), 0.0, 1.0))

    @staticmethod
    def _candidate_category_value(key, candidate):
        if str(key) == "sensor_group":
            return "+".join(sorted([str(v) for v in list(candidate.get("sensor_group", []) or [])]))
        return str(candidate.get(key, ""))

    def _optimization_evolution_spec(
        self,
        *,
        sensor_groups,
        families,
        scenarios,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
    ):
        numeric_bounds = {}
        categorical_values = {}

        if str(material_cfg.get("mode", "continuous")) == "continuous" and bool(material_cfg.get("enabled", True)):
            numeric_bounds["young"] = (float(young_range[0]), float(young_range[1]))
            numeric_bounds["damping"] = (float(damping_range[0]), float(damping_range[1]))
            numeric_bounds["poisson"] = (float(poisson_range[0]), float(poisson_range[1]))

        if bool(material_cfg.get("enabled", True)) and (len(list(families or [])) > 1):
            categorical_values["family"] = [str(v) for v in list(families or [])]

        if len(list(scenarios or [])) > 1:
            categorical_values["scenario_id"] = [str(v) for v in list(scenarios or [])]

        sensor_group_tokens = ["+".join(sorted([str(v) for v in list(group or [])])) for group in list(sensor_groups or [])]
        sensor_group_tokens = [tok for tok in sensor_group_tokens if tok]
        if len(sensor_group_tokens) > 1:
            categorical_values["sensor_group"] = sorted(set(sensor_group_tokens))

        if str(material_cfg.get("mode", "continuous")) == "preset_subset" and bool(material_cfg.get("enabled", True)):
            presets = [str(v) for v in list(material_cfg.get("presets", []) or []) if str(v)]
            if len(presets) > 1:
                categorical_values["tip_material_profile"] = sorted(set(presets))

        if bool(material_cfg.get("enabled", True)):
            numeric_bounds["object_young"] = (float(young_range[0]), float(young_range[1]))
            numeric_bounds["object_damping"] = (float(damping_range[0]), float(damping_range[1]))
            numeric_bounds["object_poisson"] = (float(poisson_range[0]), float(poisson_range[1]))

        opt_genes = set(controller_cfg.get("opt_genes", set())) if bool(controller_cfg.get("enabled", False)) else set()
        if bool(controller_cfg.get("enabled", False)):
            numeric_gene_ranges = {
                "pid_kp": controller_cfg.get("pid_kp"),
                "pid_ki": controller_cfg.get("pid_ki"),
                "pid_kd": controller_cfg.get("pid_kd"),
                "mpc_q": controller_cfg.get("mpc_q"),
                "mpc_r": controller_cfg.get("mpc_r"),
                "mpc_lf": controller_cfg.get("mpc_lf"),
                "mpc_ld": controller_cfg.get("mpc_ld"),
                "mpc_horizon": controller_cfg.get("mpc_horizon"),
                "controller_sampling_rate_hz": controller_cfg.get("controller_sampling_rate_hz"),
                "controller_input_filter_alpha": controller_cfg.get("controller_input_filter_alpha"),
                "controller_input_filter_beta": controller_cfg.get("controller_input_filter_beta"),
                "controller_input_filter_gamma": controller_cfg.get("controller_input_filter_gamma"),
            }
            for gene, bounds in numeric_gene_ranges.items():
                if gene not in opt_genes:
                    continue
                if not isinstance(bounds, (tuple, list)) or len(bounds) < 2:
                    continue
                lo_v = float(bounds[0])
                hi_v = float(bounds[1])
                if hi_v <= lo_v:
                    continue
                numeric_bounds[gene] = (lo_v, hi_v)

            if ("controller_type" in opt_genes) and (len(list(controller_cfg.get("types", []) or [])) > 1):
                categorical_values["controller_type"] = [str(v) for v in list(controller_cfg.get("types", []) or [])]
            if "controller_input_filter_method" in opt_genes:
                method_items = sorted(set([
                    str(ui_defaults.canonical_input_filter_method(v))
                    for v in list(controller_cfg.get("controller_input_filter_method", []) or [])
                ]))
                if len(method_items) > 1:
                    categorical_values["controller_input_filter_method"] = method_items

        return {
            "numeric_bounds": numeric_bounds,
            "categorical_values": categorical_values,
        }

    def _record_optimization_individual_evolution(self, candidate, spec, category_counts, evaluated_count):
        total = int(evaluated_count) + 1
        numeric_bounds = dict(spec.get("numeric_bounds", {}) or {})
        categorical_values = dict(spec.get("categorical_values", {}) or {})

        with self.state.lock:
            x_hist = getattr(self.state, "optimization_individual_index_history", None)
            if x_hist is None:
                return total
            maxlen = int(getattr(x_hist, "maxlen", 500) or 500)
            x_hist.append(float(total))

            numeric_hist = dict(getattr(self.state, "optimization_evolved_numeric_history", {}) or {})
            categorical_hist = dict(getattr(self.state, "optimization_evolved_categorical_fraction_history", {}) or {})

            for key, (lo_v, hi_v) in numeric_bounds.items():
                series = numeric_hist.get(key)
                if series is None:
                    series = collections.deque(maxlen=maxlen)
                    numeric_hist[key] = series
                series.append(float(self._normalize_to_unit(candidate.get(key, lo_v), lo_v, hi_v)))

            for key, categories in categorical_values.items():
                counts_for_key = category_counts.setdefault(key, {})
                for category in list(categories or []):
                    counts_for_key.setdefault(str(category), 0)

                chosen = self._candidate_category_value(key, candidate)
                counts_for_key.setdefault(str(chosen), 0)
                counts_for_key[str(chosen)] += 1

                key_hist = dict(categorical_hist.get(key, {}) or {})
                for category, count in counts_for_key.items():
                    series = key_hist.get(category)
                    if series is None:
                        series = collections.deque(maxlen=maxlen)
                        key_hist[category] = series
                    series.append(float(count) / float(total))
                categorical_hist[key] = key_hist

            self.state.optimization_evolved_numeric_history = numeric_hist
            self.state.optimization_evolved_categorical_fraction_history = categorical_hist

        return total

    @staticmethod
    def _clip_candidate(candidate):
        out = dict(candidate)
        out["young"] = float(np.clip(float(out.get("young", ui_defaults.OPT_YOUNG_MIN)), ui_defaults.OPT_YOUNG_MIN, ui_defaults.OPT_YOUNG_MAX))
        out["damping"] = float(np.clip(float(out.get("damping", ui_defaults.OPT_DAMPING_MIN)), ui_defaults.OPT_DAMPING_MIN, ui_defaults.OPT_DAMPING_MAX))
        out["poisson"] = float(np.clip(float(out.get("poisson", ui_defaults.OPT_POISSON_MIN)), ui_defaults.OPT_POISSON_MIN, ui_defaults.OPT_POISSON_MAX))
        out["scenario_id"] = str(out.get("scenario_id", ui_defaults.DEFAULT_SCENARIO_ID))
        out["family"] = str(out.get("family", "ideal") or "ideal")
        if "tip_body" in out:
            out["tip_body"] = sensor_defaults.canonical_tip_body_type(
                out.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE)
            )
        if "controller_type" in out:
            out["controller_type"] = str(out.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
        if "pid_kp" in out:
            out["pid_kp"] = float(np.clip(
                float(out.get("pid_kp", ui_defaults.DEFAULT_PID_KP)),
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6),
            ))
        if "pid_ki" in out:
            out["pid_ki"] = float(np.clip(
                float(out.get("pid_ki", ui_defaults.DEFAULT_PID_KI)),
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6),
            ))
        if "pid_kd" in out:
            out["pid_kd"] = float(np.clip(
                float(out.get("pid_kd", ui_defaults.DEFAULT_PID_KD)),
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6),
            ))
        if "mpc_q" in out:
            out["mpc_q"] = float(np.clip(
                float(out.get("mpc_q", ui_defaults.DEFAULT_MPC_Q)),
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9),
            ))
        if "mpc_r" in out:
            out["mpc_r"] = float(np.clip(
                float(out.get("mpc_r", ui_defaults.DEFAULT_MPC_R)),
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9),
            ))
        if "mpc_lf" in out:
            out["mpc_lf"] = float(np.clip(
                float(out.get("mpc_lf", ui_defaults.DEFAULT_MPC_LF)),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4),
            ))
        if "mpc_ld" in out:
            out["mpc_ld"] = float(np.clip(
                float(out.get("mpc_ld", ui_defaults.DEFAULT_MPC_LD)),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3),
            ))
        if "mpc_horizon" in out:
            out["mpc_horizon"] = int(np.clip(
                int(out.get("mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)),
                int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                int(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
            ))
        if "controller_sampling_rate_hz" in out:
            out["controller_sampling_rate_hz"] = float(np.clip(
                float(out.get("controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1),
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0),
            ))
        if "controller_input_filter_method" in out:
            out["controller_input_filter_method"] = str(
                ui_defaults.canonical_input_filter_method(
                    out.get("controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                )
            )
        if "controller_input_filter_alpha" in out:
            out["controller_input_filter_alpha"] = float(np.clip(
                float(out.get("controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0),
            ))
        if "controller_input_filter_beta" in out:
            out["controller_input_filter_beta"] = float(np.clip(
                float(out.get("controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0),
            ))
        if "controller_input_filter_gamma" in out:
            out["controller_input_filter_gamma"] = float(np.clip(
                float(out.get("controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0),
            ))
        if "tip_material_profile" in out:
            out["tip_material_profile"] = sensor_defaults.canonical_tip_material_profile(
                out.get("tip_material_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)
            )
        for object_key, fallback, lo, hi in (
            ("object_young", ui_defaults.OPT_YOUNG_MIN, ui_defaults.OPT_YOUNG_MIN, ui_defaults.OPT_YOUNG_MAX),
            ("object_damping", ui_defaults.OPT_DAMPING_MIN, ui_defaults.OPT_DAMPING_MIN, ui_defaults.OPT_DAMPING_MAX),
            ("object_poisson", ui_defaults.OPT_POISSON_MIN, ui_defaults.OPT_POISSON_MIN, ui_defaults.OPT_POISSON_MAX),
        ):
            if object_key in out:
                out[object_key] = float(np.clip(float(out.get(object_key, fallback)), lo, hi))
        sensor_group = out.get("sensor_group", [])
        out["sensor_group"] = [str(name) for name in list(sensor_group or []) if str(name)]
        return out

    def _build_candidate_label(self, rank, scored_item):
        candidate = dict(scored_item.get("candidate", {}) or {})
        fitness = float(scored_item.get("fitness", float("-inf")))
        family = str(candidate.get("family", "ideal"))
        scenario_id = str(candidate.get("scenario_id", ""))
        controller_type = str(candidate.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE))
        group_sz = len(list(candidate.get("sensor_group", []) or []))
        return f"#{rank} fit={fitness:.4f} | {family} | {controller_type} | {scenario_id} | sensors={group_sz}"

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

    def _on_select_saved_optimization_result(self, sender, app_data, user_data):
        self.optimization_selected_saved_result = str(app_data or "").strip()

    def _on_select_best_candidate(self, sender, app_data, user_data):
        self.optimization_selected_best_candidate = str(app_data or "").strip()

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        config = self._clip_candidate(candidate)
        sensor_group = self._expand_sensor_group_with_synced_peers(config.get("sensor_group", []))
        family = str(config.get("family", "ideal") or "ideal")

        with self.state.lock:
            overrides = {
                str(k): dict(v)
                for k, v in dict(baseline_overrides or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }

            for sensor_name in sensor_group:
                prev = dict(overrides.get(sensor_name, {}) or {})
                prev["model"] = self._build_sensor_model_name(family)
                if "tip_body" in config:
                    prev["tip_body"] = sensor_defaults.canonical_tip_body_type(
                        config.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE)
                    )
                if "tip_material_profile" in config:
                    profile = sensor_defaults.canonical_tip_material_profile(
                        config.get("tip_material_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)
                    )
                    profile_defaults = self._tip_material_defaults_for_profile(profile)
                    prev["tip_material_profile_mode"] = "preset"
                    prev["tip_material_profile"] = str(profile)
                    prev["material_profile"] = str(profile)
                    prev["young"] = float(profile_defaults.get("young", ui_defaults.OPT_YOUNG_MIN))
                    prev["damping"] = float(profile_defaults.get("damping", ui_defaults.OPT_DAMPING_MIN))
                    prev["poisson"] = float(profile_defaults.get("poisson", ui_defaults.OPT_POISSON_MIN))
                else:
                    if "young" in config:
                        prev["young"] = float(config["young"])
                    if "damping" in config:
                        prev["damping"] = float(config["damping"])
                    if "poisson" in config:
                        prev["poisson"] = float(config["poisson"])
                    prev["tip_material_profile_mode"] = "custom"
                overrides[sensor_name] = prev

            self.state.sensor_model_overrides = overrides
            self.state.scenario_id = str(config["scenario_id"])
            if all(k in config for k in ("object_young", "object_damping", "object_poisson")):
                self.state.grasped_object_material_override_params = ui_defaults.object_material_params_from_continuous(
                    config.get("object_young", ui_defaults.OPT_YOUNG_MIN),
                    config.get("object_damping", ui_defaults.OPT_DAMPING_MIN),
                    config.get("object_poisson", ui_defaults.OPT_POISSON_MIN),
                )
            else:
                self.state.grasped_object_material_override_params = None
            if "object_material_preset" in config:
                self.state.grasped_object_material_preset = str(
                    ui_defaults.canonical_object_material_preset(
                        config.get("object_material_preset", getattr(self.state, "grasped_object_material_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced")))
                    )
                )
            if "controller_type" in config:
                self.state.controller_type = str(config.get("controller_type", self.state.controller_type))
            for key in (
                "pid_kp",
                "pid_ki",
                "pid_kd",
                "mpc_q",
                "mpc_r",
                "mpc_lf",
                "mpc_ld",
            ):
                if key in config:
                    setattr(self.state, key, float(config.get(key, getattr(self.state, key))))
            if "mpc_horizon" in config:
                self.state.mpc_horizon = int(config.get("mpc_horizon", self.state.mpc_horizon))
            if "controller_sampling_rate_hz" in config:
                self.state.controller_sampling_rate_hz = float(config.get("controller_sampling_rate_hz", self.state.controller_sampling_rate_hz))
            if "controller_input_filter_method" in config:
                self.state.controller_input_filter_method = str(
                    ui_defaults.canonical_input_filter_method(
                        config.get("controller_input_filter_method", getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")))
                    )
                )
            if "controller_input_filter_alpha" in config:
                self.state.controller_input_filter_alpha = float(config.get("controller_input_filter_alpha", self.state.controller_input_filter_alpha))
            if "controller_input_filter_beta" in config:
                self.state.controller_input_filter_beta = float(config.get("controller_input_filter_beta", getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))))
            if "controller_input_filter_gamma" in config:
                self.state.controller_input_filter_gamma = float(config.get("controller_input_filter_gamma", getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))))
            self.state.controller_input_filter_enabled = True

            active_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            if active_type == "MPC":
                self.state.mpc_controller_input_filter_method = str(getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD", "abg")))
                self.state.mpc_controller_input_filter_alpha = float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA))
                self.state.mpc_controller_input_filter_beta = float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA", 0.18)))
                self.state.mpc_controller_input_filter_gamma = float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA", 0.02)))
            else:
                self.state.pid_controller_input_filter_method = str(getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD", "lpf")))
                self.state.pid_controller_input_filter_alpha = float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA))
                self.state.pid_controller_input_filter_beta = float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA", 0.10)))
                self.state.pid_controller_input_filter_gamma = float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA", 0.01)))
            self.state.optimization_status = (
                f"running generation {int(getattr(self.state, 'optimization_generation', 0))}"
                f" | {family} | {str(getattr(self.state, 'controller_type', ui_defaults.DEFAULT_CONTROLLER_TYPE))} | {self.state.scenario_id}"
            )

        if use_ui_reset:
            self._request_full_env_reset(preserve_camera=True)
        else:
            self._request_worker_reset()

    @staticmethod
    def _evaluation_scenario_sequence(candidate, scenario_pool):
        seen = set()
        ordered_pool = []
        for value in list(scenario_pool or []):
            scenario_id = str(value or "").strip()
            if not scenario_id or scenario_id in seen:
                continue
            ordered_pool.append(scenario_id)
            seen.add(scenario_id)

        if ordered_pool:
            return ordered_pool

        fallback = str(candidate.get("scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
        return [fallback]

    @staticmethod
    def _scenario_duration_s(scenario_id):
        try:
            scenario = get_scenario(str(scenario_id))
        except Exception:
            return None

        max_candidates = []
        times = getattr(scenario, "times", None)
        if times is not None and len(times) > 0:
            max_candidates.append(float(times[-1]))
        t_force = getattr(scenario, "target_force_times", None)
        if t_force is not None and len(t_force) > 0:
            max_candidates.append(float(t_force[-1]))
        if not max_candidates:
            return None
        return float(max(max_candidates))

    def _scenario_eval_budget_s(self, scenario_id):
        sid = str(scenario_id or ui_defaults.DEFAULT_SCENARIO_ID)
        scenario_duration = self._scenario_duration_s(sid)

        with self.state.lock:
            tuning_map = dict(getattr(self.state, "scenario_runtime_tuning", {}) or {})
            active_sid = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            active_end = float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)))

        entry = dict(tuning_map.get(sid, {}) or {})
        if "end_time_s" in entry:
            try:
                end_time = float(entry.get("end_time_s", active_end))
            except (TypeError, ValueError):
                end_time = float(active_end)
        elif sid == active_sid:
            end_time = float(active_end)
        elif scenario_duration is not None:
            end_time = float(scenario_duration)
        else:
            end_time = float(ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S)

        end_time = float(np.clip(
            end_time,
            float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
            float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
        ))
        return float(max(1e-3, end_time))

    @staticmethod
    def _optimization_eval_poll_sleep_s(speed_scale):
        """Return optimization polling sleep with high-speed scaling support."""

        scale = float(max(1e-6, float(speed_scale)))
        return float(max(5e-4, 0.05 / scale))

    @staticmethod
    def _optimization_segment_wall_timeout_s(sub_segment_duration, speed_scale):
        """Return watchdog timeout that still scales for high speed factors."""

        duration_s = float(max(1e-3, float(sub_segment_duration)))
        scale = float(max(1e-6, float(speed_scale)))
        return float(max(0.4, (duration_s / scale) * 20.0))

    def _evaluate_candidate(self, candidate, baseline_overrides, *, scenario_pool=None, rng=None):
        _ = rng
        eval_scenarios = self._evaluation_scenario_sequence(candidate, scenario_pool)

        use_noisy_measurement = bool(
            getattr(
                self,
                "optimization_use_noisy_measurement",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True),
            )
        )

        speed_scale = float(np.clip(
            float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
            ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
            ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
        ))
        poll_sleep_s = self._optimization_eval_poll_sleep_s(speed_scale)
        scenario_budgets = [self._scenario_eval_budget_s(scenario_id) for scenario_id in eval_scenarios]
        eval_duration = float(max(1e-3, sum(float(v) for v in scenario_budgets)))
        warmup_ratio = float(np.clip(
            float(getattr(self, "optimization_fitness_warmup_ratio", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_RATIO", 0.30))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_RATIO_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_RATIO_MAX", 1.0),
        ))
        warmup_cap_s = float(np.clip(
            float(getattr(self, "optimization_fitness_warmup_cap_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_CAP_S", 0.35))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_CAP_S_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_CAP_S_MAX", 5.0),
        ))
        warmup_duration = min(float(warmup_cap_s), float(warmup_ratio * eval_duration))

        force_errors = []
        ideal_input_gaps = []
        overshoots = []
        command_efforts = []

        total_sim_elapsed = 0.0
        rolled_segments = 0
        pending_budgets = [float(v) for v in scenario_budgets]
        active_idx = 0
        budget_guard = 0

        while True:
            if not pending_budgets or max(pending_budgets) <= 1e-6:
                break

            if budget_guard > (len(eval_scenarios) * 256):
                break
            budget_guard += 1

            idx = None
            for step in range(len(eval_scenarios)):
                candidate_idx = (active_idx + step) % len(eval_scenarios)
                if float(pending_budgets[candidate_idx]) > 1e-6:
                    idx = candidate_idx
                    break
            if idx is None:
                break

            active_idx = idx
            budget_s = float(pending_budgets[idx])
            pending_budgets[idx] = 0.0

            with self.state.lock:
                if bool(getattr(self.state, "optimization_stop_requested", False)):
                    return float("-inf"), {"stopped": True}

            eval_scenario_id = str(eval_scenarios[idx])
            # Budget already represents the configured per-scenario evaluation window.
            # Consume it in one pass to avoid rollover-induced duplicate scenario resets.
            sub_segment_duration = float(max(1e-3, budget_s))

            eval_candidate = dict(candidate)
            eval_candidate["scenario_id"] = str(eval_scenario_id)
            self._apply_candidate_to_runtime(eval_candidate, baseline_overrides, use_ui_reset=False)
            if not self._wait_for_optimization_runtime_reset(timeout_s=12.0):
                raise RuntimeError(
                    "Optimization runtime reset timed out. Strict sensor resolution likely rejected an invalid sensor model configuration."
                )

            wall_deadline = time.perf_counter() + self._optimization_segment_wall_timeout_s(
                sub_segment_duration,
                speed_scale,
            )
            debug_event = getattr(self.state, "optimization_debug_update_event", None)
            if isinstance(debug_event, threading.Event):
                debug_event.clear()
            sim_start = None
            sim_elapsed = 0.0
            hit_wall_deadline = False
            last_debug_seq = -1

            while True:
                with self.state.lock:
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        return float("-inf"), {"stopped": True}
                    dbg = getattr(self.state, "debug_info", {}) or {}
                    dbg_seq = int(getattr(self.state, "optimization_debug_update_seq", 0) or 0)
                    sim_now = float(dbg.get("sim_time_s", 0.0) or 0.0)
                    target = float(dbg.get("target_force", 0.0) or 0.0)
                    controller_input = float(dbg.get("smart_force", 0.0) or 0.0)
                    ideal_force = float(dbg.get("ideal_force", 0.0) or 0.0)
                    grip_cmd = abs(float(dbg.get("grip_cmd", 0.0) or 0.0))

                if sim_start is None:
                    sim_start = sim_now
                sim_elapsed = max(0.0, sim_now - sim_start)

                if sim_elapsed >= sub_segment_duration:
                    break
                if time.perf_counter() >= wall_deadline:
                    hit_wall_deadline = True
                    break
                if dbg_seq != last_debug_seq:
                    last_debug_seq = dbg_seq
                    if use_noisy_measurement:
                        measured = controller_input
                    else:
                        measured = ideal_force

                    absolute_elapsed = float(total_sim_elapsed + sim_elapsed)
                    if absolute_elapsed >= warmup_duration:
                        force_errors.append(abs(target - measured))
                        ideal_input_gaps.append(abs(ideal_force - controller_input))
                        overshoots.append(max(0.0, abs(measured) - abs(target)))
                        command_efforts.append(grip_cmd)

                if isinstance(debug_event, threading.Event):
                    debug_event.wait(timeout=poll_sleep_s)
                    debug_event.clear()
                else:
                    time.sleep(poll_sleep_s)

            consumed = float(min(sub_segment_duration, max(0.0, sim_elapsed)))
            total_sim_elapsed += consumed
            if hit_wall_deadline:
                # Preserve diagnostics for slow/blocked runtime; no rollover transfer.
                rolled_segments += 1

            active_idx = int((idx + 1) % len(eval_scenarios))

        if not force_errors:
            return -1e6, {
                "mean_abs_error": float("inf"),
                "mean_abs_ideal_input_gap": float("inf"),
                "mean_overshoot": float("inf"),
                "std_abs_error": float("inf"),
                "mean_abs_command": float("inf"),
                "eval_scenario_id": str(eval_scenarios[0]),
                "eval_scenario_ids": list(eval_scenarios),
                "scenario_rollovers": int(rolled_segments),
            }

        mean_error = float(np.mean(force_errors))
        mean_ideal_input_gap = float(np.mean(ideal_input_gaps)) if ideal_input_gaps else 0.0
        mean_overshoot = float(np.mean(overshoots)) if overshoots else 0.0
        std_abs_error = float(np.std(force_errors)) if len(force_errors) > 1 else 0.0
        mean_abs_command = float(np.mean(command_efforts)) if command_efforts else 0.0
        error_weight = float(np.clip(
            float(getattr(self, "optimization_fitness_error_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT", 1.0))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_ERROR_WEIGHT_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_ERROR_WEIGHT_MAX", 10.0),
        ))
        ideal_input_weight = float(np.clip(
            float(getattr(self, "optimization_fitness_ideal_input_similarity_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT", 0.35))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MAX", 10.0),
        ))
        overshoot_weight = float(np.clip(
            float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX", 10.0),
        ))
        stability_weight = float(np.clip(
            float(getattr(self, "optimization_fitness_stability_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT", 0.20))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MAX", 10.0),
        ))
        command_effort_weight = float(np.clip(
            float(getattr(self, "optimization_fitness_command_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT", 0.05))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MAX", 5.0),
        ))

        # Maximize fitness by minimizing multi-objective penalties across tracking and control realism.
        fitness = float(-(
            (error_weight * mean_error)
            + (ideal_input_weight * mean_ideal_input_gap)
            + (overshoot_weight * mean_overshoot)
            + (stability_weight * std_abs_error)
            + (command_effort_weight * mean_abs_command)
        ))
        return fitness, {
            "mean_abs_error": mean_error,
            "mean_abs_ideal_input_gap": mean_ideal_input_gap,
            "mean_overshoot": mean_overshoot,
            "std_abs_error": std_abs_error,
            "mean_abs_command": mean_abs_command,
            "error_weight": error_weight,
            "ideal_input_weight": ideal_input_weight,
            "overshoot_weight": overshoot_weight,
            "stability_weight": stability_weight,
            "command_effort_weight": command_effort_weight,
            "warmup_duration_s": float(warmup_duration),
            "eval_scenario_id": str(eval_scenarios[0]),
            "eval_scenario_ids": list(eval_scenarios),
            "scenario_rollovers": int(rolled_segments),
            "eval_sim_covered_s": float(total_sim_elapsed),
        }

    def _random_candidate(
        self,
        rng,
        sensor_groups,
        families,
        scenarios,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
    ):
        family = str(rng.choice(families))
        candidate = {
            "sensor_group": list(rng.choice(sensor_groups)),
            "family": family,
            "scenario_id": str(rng.choice(scenarios)),
            "tip_body": sensor_defaults.canonical_tip_body_type(material_cfg.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE)),
        }
        if str(material_cfg.get("mode", "continuous")) == "continuous":
            if bool(material_cfg.get("enabled", True)):
                candidate["young"] = self._sample_uniform(rng, young_range[0], young_range[1])
                candidate["damping"] = self._sample_uniform(rng, damping_range[0], damping_range[1])
                candidate["poisson"] = self._sample_uniform(rng, poisson_range[0], poisson_range[1])
            else:
                candidate["young"] = float(material_cfg.get("fixed_young", young_range[0]))
                candidate["damping"] = float(material_cfg.get("fixed_damping", damping_range[0]))
                candidate["poisson"] = float(material_cfg.get("fixed_poisson", poisson_range[0]))
        else:
            if bool(material_cfg.get("enabled", True)):
                profile = str(rng.choice(material_cfg.get("presets", [sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE])))
            else:
                profile = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))
            candidate["tip_material_profile"] = sensor_defaults.canonical_tip_material_profile(profile)

        if bool(material_cfg.get("enabled", True)):
            candidate["object_young"] = self._sample_uniform(rng, young_range[0], young_range[1])
            candidate["object_damping"] = self._sample_uniform(rng, damping_range[0], damping_range[1])
            candidate["object_poisson"] = self._sample_uniform(rng, poisson_range[0], poisson_range[1])
        else:
            fixed_object = ui_defaults.object_material_continuous_from_preset(
                material_cfg.get("fixed_object_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
            )
            candidate["object_young"] = float(fixed_object.get("young", ui_defaults.OPT_YOUNG_MIN))
            candidate["object_damping"] = float(fixed_object.get("damping", ui_defaults.OPT_DAMPING_MIN))
            candidate["object_poisson"] = float(fixed_object.get("poisson", ui_defaults.OPT_POISSON_MIN))
        if bool(controller_cfg.get("enabled", False)):
            opt_genes = set(controller_cfg.get("opt_genes", set()))
            fixed = dict(controller_cfg.get("fixed", {}))
            candidate.update(
                {
                    "controller_type": str(rng.choice(controller_cfg["types"])) if "controller_type" in opt_genes else str(fixed.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)),
                    "pid_kp": self._sample_uniform(rng, *controller_cfg["pid_kp"]) if "pid_kp" in opt_genes else float(fixed.get("pid_kp", ui_defaults.DEFAULT_PID_KP)),
                    "pid_ki": self._sample_uniform(rng, *controller_cfg["pid_ki"]) if "pid_ki" in opt_genes else float(fixed.get("pid_ki", ui_defaults.DEFAULT_PID_KI)),
                    "pid_kd": self._sample_uniform(rng, *controller_cfg["pid_kd"]) if "pid_kd" in opt_genes else float(fixed.get("pid_kd", ui_defaults.DEFAULT_PID_KD)),
                    "mpc_q": self._sample_uniform(rng, *controller_cfg["mpc_q"]) if "mpc_q" in opt_genes else float(fixed.get("mpc_q", ui_defaults.DEFAULT_MPC_Q)),
                    "mpc_r": self._sample_uniform(rng, *controller_cfg["mpc_r"]) if "mpc_r" in opt_genes else float(fixed.get("mpc_r", ui_defaults.DEFAULT_MPC_R)),
                    "mpc_lf": self._sample_uniform(rng, *controller_cfg["mpc_lf"]) if "mpc_lf" in opt_genes else float(fixed.get("mpc_lf", ui_defaults.DEFAULT_MPC_LF)),
                    "mpc_ld": self._sample_uniform(rng, *controller_cfg["mpc_ld"]) if "mpc_ld" in opt_genes else float(fixed.get("mpc_ld", ui_defaults.DEFAULT_MPC_LD)),
                    "mpc_horizon": int(round(self._sample_uniform(rng, *controller_cfg["mpc_horizon"]))) if "mpc_horizon" in opt_genes else int(fixed.get("mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)),
                    "controller_sampling_rate_hz": self._sample_uniform(rng, *controller_cfg["controller_sampling_rate_hz"]) if "controller_sampling_rate_hz" in opt_genes else float(fixed.get("controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                    "controller_input_filter_method": str(rng.choice(controller_cfg["controller_input_filter_method"])) if "controller_input_filter_method" in opt_genes else str(fixed.get("controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))),
                    "controller_input_filter_alpha": self._sample_uniform(rng, *controller_cfg["controller_input_filter_alpha"]) if "controller_input_filter_alpha" in opt_genes else float(fixed.get("controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                    "controller_input_filter_beta": self._sample_uniform(rng, *controller_cfg["controller_input_filter_beta"]) if "controller_input_filter_beta" in opt_genes else float(fixed.get("controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                    "controller_input_filter_gamma": self._sample_uniform(rng, *controller_cfg["controller_input_filter_gamma"]) if "controller_input_filter_gamma" in opt_genes else float(fixed.get("controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                }
            )
        else:
            candidate.update(dict(controller_cfg.get("fixed_manual", {}) or {}))
        return self._clip_candidate(candidate)

    def _mutate_candidate(
        self,
        rng,
        base,
        sensor_groups,
        families,
        scenarios,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
    ):
        out = dict(base)
        out["tip_body"] = sensor_defaults.canonical_tip_body_type(
            out.get("tip_body", material_cfg.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE))
        )
        mutation_ratio = float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO))

        if rng.random() < 0.2:
            out["sensor_group"] = list(rng.choice(sensor_groups))
        if bool(material_cfg.get("enabled", True)) and rng.random() < 0.2:
            out["family"] = str(rng.choice(families))
        if rng.random() < 0.3:
            out["scenario_id"] = str(rng.choice(scenarios))

        young_span = max(1.0, float(young_range[1] - young_range[0]))
        damping_span = max(1e-6, float(damping_range[1] - damping_range[0]))
        poisson_span = max(1e-6, float(poisson_range[1] - poisson_range[0]))

        if str(material_cfg.get("mode", "continuous")) == "continuous":
            if bool(material_cfg.get("enabled", True)):
                out["young"] = float(out.get("young", young_range[0])) + rng.normalvariate(0.0, mutation_ratio * young_span)
                out["damping"] = float(out.get("damping", damping_range[0])) + rng.normalvariate(0.0, mutation_ratio * damping_span)
                out["poisson"] = float(out.get("poisson", poisson_range[0])) + rng.normalvariate(0.0, mutation_ratio * poisson_span)
            else:
                out["young"] = float(material_cfg.get("fixed_young", young_range[0]))
                out["damping"] = float(material_cfg.get("fixed_damping", damping_range[0]))
                out["poisson"] = float(material_cfg.get("fixed_poisson", poisson_range[0]))
        elif bool(material_cfg.get("enabled", True)) and rng.random() < 0.2:
            out["tip_material_profile"] = str(rng.choice(material_cfg.get("presets", [sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE])))
        else:
            out["tip_material_profile"] = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))

        if bool(material_cfg.get("enabled", True)):
            out["object_young"] = float(out.get("object_young", young_range[0])) + rng.normalvariate(0.0, mutation_ratio * young_span)
            out["object_damping"] = float(out.get("object_damping", damping_range[0])) + rng.normalvariate(0.0, mutation_ratio * damping_span)
            out["object_poisson"] = float(out.get("object_poisson", poisson_range[0])) + rng.normalvariate(0.0, mutation_ratio * poisson_span)
        else:
            fixed_object = ui_defaults.object_material_continuous_from_preset(
                material_cfg.get("fixed_object_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
            )
            out["object_young"] = float(fixed_object.get("young", ui_defaults.OPT_YOUNG_MIN))
            out["object_damping"] = float(fixed_object.get("damping", ui_defaults.OPT_DAMPING_MIN))
            out["object_poisson"] = float(fixed_object.get("poisson", ui_defaults.OPT_POISSON_MIN))

        if bool(controller_cfg.get("enabled", False)):
            opt_genes = set(controller_cfg.get("opt_genes", set()))
            if ("controller_type" in opt_genes) and rng.random() < 0.2:
                out["controller_type"] = str(rng.choice(controller_cfg["types"]))
            if ("controller_input_filter_method" in opt_genes) and rng.random() < 0.2:
                out["controller_input_filter_method"] = str(rng.choice(controller_cfg["controller_input_filter_method"]))

            for key, span_key in (
                ("pid_kp", "pid_kp"),
                ("pid_ki", "pid_ki"),
                ("pid_kd", "pid_kd"),
                ("mpc_q", "mpc_q"),
                ("mpc_r", "mpc_r"),
                ("mpc_lf", "mpc_lf"),
                ("mpc_ld", "mpc_ld"),
                ("controller_sampling_rate_hz", "controller_sampling_rate_hz"),
                ("controller_input_filter_alpha", "controller_input_filter_alpha"),
                ("controller_input_filter_beta", "controller_input_filter_beta"),
                ("controller_input_filter_gamma", "controller_input_filter_gamma"),
            ):
                lo, hi = controller_cfg[span_key]
                span = max(1e-9, float(hi - lo))
                curr = float(out.get(key, lo))
                if key in opt_genes:
                    out[key] = curr + rng.normalvariate(0.0, mutation_ratio * span)

            lo_h, hi_h = controller_cfg["mpc_horizon"]
            if "mpc_horizon" in opt_genes:
                out["mpc_horizon"] = int(round(float(out.get("mpc_horizon", lo_h)) + rng.normalvariate(0.0, max(1.0, mutation_ratio * max(1.0, hi_h - lo_h)))))

        out = self._clip_candidate(out)
        if str(material_cfg.get("mode", "continuous")) == "continuous":
            out["young"] = float(np.clip(out["young"], young_range[0], young_range[1]))
            out["damping"] = float(np.clip(out["damping"], damping_range[0], damping_range[1]))
            out["poisson"] = float(np.clip(out["poisson"], poisson_range[0], poisson_range[1]))

        if bool(material_cfg.get("enabled", True)):
            out["object_young"] = float(np.clip(float(out.get("object_young", young_range[0])), young_range[0], young_range[1]))
            out["object_damping"] = float(np.clip(float(out.get("object_damping", damping_range[0])), damping_range[0], damping_range[1]))
            out["object_poisson"] = float(np.clip(float(out.get("object_poisson", poisson_range[0])), poisson_range[0], poisson_range[1]))

        if bool(controller_cfg.get("enabled", False)):
            for key in (
                "pid_kp",
                "pid_ki",
                "pid_kd",
                "mpc_q",
                "mpc_r",
                "mpc_lf",
                "mpc_ld",
                "controller_sampling_rate_hz",
                "controller_input_filter_alpha",
                "controller_input_filter_beta",
                "controller_input_filter_gamma",
            ):
                lo, hi = controller_cfg[key]
                out[key] = float(np.clip(float(out.get(key, lo)), lo, hi))
            lo_h, hi_h = controller_cfg["mpc_horizon"]
            out["mpc_horizon"] = int(np.clip(int(out.get("mpc_horizon", lo_h)), int(lo_h), int(hi_h)))
        else:
            out.update(dict(controller_cfg.get("fixed_manual", {}) or {}))

        return out

    @staticmethod
    def _continuous_gene_specs(young_range, damping_range, poisson_range, material_cfg, controller_cfg):
        specs = []
        if str(material_cfg.get("mode", "continuous")) == "continuous" and bool(material_cfg.get("enabled", True)):
            specs.extend([
                {"key": "young", "lo": float(young_range[0]), "hi": float(young_range[1]), "integer": False},
                {"key": "damping", "lo": float(damping_range[0]), "hi": float(damping_range[1]), "integer": False},
                {"key": "poisson", "lo": float(poisson_range[0]), "hi": float(poisson_range[1]), "integer": False},
            ])
        if bool(material_cfg.get("enabled", True)):
            specs.extend([
                {"key": "object_young", "lo": float(young_range[0]), "hi": float(young_range[1]), "integer": False},
                {"key": "object_damping", "lo": float(damping_range[0]), "hi": float(damping_range[1]), "integer": False},
                {"key": "object_poisson", "lo": float(poisson_range[0]), "hi": float(poisson_range[1]), "integer": False},
            ])

        if bool(controller_cfg.get("enabled", False)):
            opt_genes = set(controller_cfg.get("opt_genes", set()))
            for key in (
                "pid_kp",
                "pid_ki",
                "pid_kd",
                "mpc_q",
                "mpc_r",
                "mpc_lf",
                "mpc_ld",
                "controller_sampling_rate_hz",
                "controller_input_filter_alpha",
                "controller_input_filter_beta",
                "controller_input_filter_gamma",
            ):
                if key in opt_genes and (key in controller_cfg):
                    lo, hi = controller_cfg[key]
                    specs.append({"key": key, "lo": float(lo), "hi": float(hi), "integer": False})
            if "mpc_horizon" in opt_genes and ("mpc_horizon" in controller_cfg):
                lo, hi = controller_cfg["mpc_horizon"]
                specs.append({"key": "mpc_horizon", "lo": float(lo), "hi": float(hi), "integer": True})
        return specs

    @staticmethod
    def _candidate_to_vector(candidate, specs):
        out = []
        for spec in list(specs or []):
            key = str(spec.get("key"))
            lo = float(spec.get("lo", 0.0))
            hi = float(spec.get("hi", lo))
            span = max(1e-12, hi - lo)
            raw = float(candidate.get(key, lo))
            normalized = (raw - lo) / span
            out.append(float(np.clip(normalized, 0.0, 1.0)))
        return np.asarray(out, dtype=np.float64)

    @staticmethod
    def _vector_to_candidate(base_candidate, specs, vec):
        out = dict(base_candidate)
        arr = np.asarray(vec, dtype=np.float64).reshape(-1)
        for idx, spec in enumerate(list(specs or [])):
            if idx >= arr.size:
                break
            key = str(spec.get("key"))
            lo = float(spec.get("lo", -1e12))
            hi = float(spec.get("hi", 1e12))
            span = max(1e-12, hi - lo)
            unit = float(np.clip(float(arr[idx]), 0.0, 1.0))
            val = float(np.clip(lo + (unit * span), lo, hi))
            if bool(spec.get("integer", False)):
                out[key] = int(np.clip(int(round(val)), int(round(lo)), int(round(hi))))
            else:
                out[key] = float(val)
        return out

    @staticmethod
    def _psd_covariance(cov, diag_floor):
        cov_arr = np.asarray(cov, dtype=np.float64)
        if cov_arr.ndim != 2 or cov_arr.shape[0] != cov_arr.shape[1]:
            return None
        cov_sym = 0.5 * (cov_arr + cov_arr.T)
        eigvals, eigvecs = np.linalg.eigh(cov_sym)
        floor = float(max(1e-12, diag_floor))
        eigvals = np.maximum(eigvals, floor)
        return (eigvecs @ np.diag(eigvals) @ eigvecs.T).astype(np.float64)

    def _cmaes_next_population(
        self,
        rng,
        scored,
        pop_size,
        elite_count,
        sensor_groups,
        families,
        scenarios,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
        cma_state,
    ):
        elites = [dict(item.get("candidate", {}) or {}) for item in list(scored or [])[: int(max(1, elite_count))]]
        if not elites:
            return []

        specs = self._continuous_gene_specs(
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
            controller_cfg,
        )
        if not specs:
            next_population = [dict(c) for c in elites]
            while len(next_population) < int(pop_size):
                parent = dict(rng.choice(elites))
                child = self._mutate_candidate(
                    rng,
                    parent,
                    sensor_groups,
                    families,
                    scenarios,
                    young_range,
                    damping_range,
                    poisson_range,
                    material_cfg,
                    controller_cfg,
                )
                next_population.append(child)
            return next_population

        elite_frac = float(np.clip(
            float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
            getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MIN", 0.05),
            getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MAX", 0.9),
        ))
        mean_lr = float(np.clip(
            float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
            getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MIN", 0.05),
            getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MAX", 1.0),
        ))
        cov_lr = float(np.clip(
            float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
            getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MIN", 0.01),
            getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MAX", 1.0),
        ))
        step_scale = float(np.clip(
            float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
            getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MIN", 0.05),
            getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MAX", 3.0),
        ))
        cov_reg = float(np.clip(
            float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
            getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MIN", 1e-8),
            getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MAX", 1e-2),
        ))
        category_mut_prob = float(np.clip(
            float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
            getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX", 1.0),
        ))

        elite_for_cov_n = max(int(max(1, round(float(pop_size) * elite_frac))), int(elite_count))
        elite_for_cov = [dict(item.get("candidate", {}) or {}) for item in list(scored or [])[:elite_for_cov_n]]

        X = np.asarray([self._candidate_to_vector(c, specs) for c in elite_for_cov], dtype=np.float64)
        d = int(X.shape[1])
        # Operate in normalized [0,1] gene space to avoid scale-dominance across
        # parameters with very different numeric ranges (e.g. young vs damping).
        base_diag = np.full(d, 0.01, dtype=np.float64)

        elite_mean = np.mean(X, axis=0)
        if X.shape[0] >= 2:
            elite_cov = np.cov(X, rowvar=False)
        else:
            elite_cov = np.diag(base_diag)

        prev_mean = cma_state.get("mean")
        prev_cov = cma_state.get("cov")
        if prev_mean is None or np.asarray(prev_mean).shape != elite_mean.shape:
            new_mean = elite_mean
        else:
            new_mean = ((1.0 - mean_lr) * np.asarray(prev_mean, dtype=np.float64)) + (mean_lr * elite_mean)

        if prev_cov is None or np.asarray(prev_cov).shape != np.asarray(elite_cov).shape:
            mixed_cov = np.asarray(elite_cov, dtype=np.float64)
        else:
            mixed_cov = ((1.0 - cov_lr) * np.asarray(prev_cov, dtype=np.float64)) + (cov_lr * np.asarray(elite_cov, dtype=np.float64))

        diag_anchor = max(1e-12, float(np.mean(base_diag)))
        reg_cov = np.asarray(mixed_cov, dtype=np.float64) + ((cov_reg * diag_anchor) * np.eye(d, dtype=np.float64))
        new_cov = self._psd_covariance(reg_cov, diag_floor=diag_anchor * 1e-6)
        if new_cov is None:
            new_cov = np.diag(base_diag)

        cma_state["mean"] = np.asarray(new_mean, dtype=np.float64)
        cma_state["cov"] = np.asarray(new_cov, dtype=np.float64)

        sample_cov = self._psd_covariance((step_scale ** 2) * np.asarray(new_cov, dtype=np.float64), diag_floor=diag_anchor * 1e-6)
        if sample_cov is None:
            sample_cov = np.diag(np.maximum((step_scale ** 2) * base_diag, 1e-12))

        children_n = max(0, int(pop_size) - len(elites))
        np_rng = np.random.default_rng(int(rng.randrange(2**32 - 1)))
        samples = np_rng.multivariate_normal(np.asarray(new_mean, dtype=np.float64), np.asarray(sample_cov, dtype=np.float64), size=children_n) if children_n > 0 else np.zeros((0, d), dtype=np.float64)

        next_population = [self._clip_candidate(dict(c)) for c in elites]
        opt_genes = set(controller_cfg.get("opt_genes", set())) if bool(controller_cfg.get("enabled", False)) else set()
        for i in range(children_n):
            parent = dict(rng.choice(elites))
            child = self._vector_to_candidate(parent, specs, samples[i])

            if rng.random() < category_mut_prob:
                child["sensor_group"] = list(rng.choice(sensor_groups))
            if bool(material_cfg.get("enabled", True)) and (rng.random() < category_mut_prob):
                child["family"] = str(rng.choice(families))
            if rng.random() < category_mut_prob:
                child["scenario_id"] = str(rng.choice(scenarios))

            if str(material_cfg.get("mode", "continuous")) == "preset_subset":
                if bool(material_cfg.get("enabled", True)) and (rng.random() < category_mut_prob):
                    child["tip_material_profile"] = str(rng.choice(material_cfg.get("presets", [sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE])))
                elif not bool(material_cfg.get("enabled", True)):
                    child["tip_material_profile"] = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))

            if not bool(material_cfg.get("enabled", True)):
                fixed_object = ui_defaults.object_material_continuous_from_preset(
                    material_cfg.get("fixed_object_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
                )
                child["object_young"] = float(fixed_object.get("young", ui_defaults.OPT_YOUNG_MIN))
                child["object_damping"] = float(fixed_object.get("damping", ui_defaults.OPT_DAMPING_MIN))
                child["object_poisson"] = float(fixed_object.get("poisson", ui_defaults.OPT_POISSON_MIN))

            if bool(controller_cfg.get("enabled", False)) and ("controller_type" in opt_genes) and (rng.random() < category_mut_prob):
                child["controller_type"] = str(rng.choice(controller_cfg.get("types", [ui_defaults.DEFAULT_CONTROLLER_TYPE])))

            next_population.append(self._clip_candidate(child))

        return next_population

    def _wait_for_optimization_runtime_reset(self, timeout_s=12.0):
        deadline = time.perf_counter() + float(max(0.1, timeout_s))
        reset_event = getattr(self.state, "optimization_runtime_reset_event", None)
        if isinstance(reset_event, threading.Event):
            while time.perf_counter() < deadline:
                with self.state.lock:
                    if not bool(getattr(self.state, "reset_flag", False)):
                        return True
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        return False
                wait_s = min(0.05, max(1e-3, deadline - time.perf_counter()))
                if reset_event.wait(timeout=wait_s):
                    with self.state.lock:
                        return (not bool(getattr(self.state, "reset_flag", False)))
            return False

        while time.perf_counter() < deadline:
            with self.state.lock:
                if not bool(getattr(self.state, "reset_flag", False)):
                    return True
                if bool(getattr(self.state, "optimization_stop_requested", False)):
                    return False
            time.sleep(0.01)
        return False

    def _run_optimization_worker(self, progress_callback=None, raise_on_failure=False):
        def _emit_progress(payload):
            if not callable(progress_callback):
                return
            try:
                progress_callback(dict(payload or {}))
            except Exception:
                pass

        rng = random.Random()
        with self.state.lock:
            baseline = {
                "sensor_model_overrides": {
                    str(k): dict(v)
                    for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                    if isinstance(k, str) and isinstance(v, dict)
                },
                "scenario_id": str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID)),
                "grasped_object_material_preset": str(
                    ui_defaults.canonical_object_material_preset(
                        getattr(self.state, "grasped_object_material_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
                    )
                ),
                "grasped_object_material_override_params": dict(
                    getattr(self.state, "grasped_object_material_override_params", {}) or {}
                ),
                "target_force": float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE)),
                "controller_type": str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)),
                "pid_kp": float(getattr(self.state, "pid_kp", ui_defaults.DEFAULT_PID_KP)),
                "pid_ki": float(getattr(self.state, "pid_ki", ui_defaults.DEFAULT_PID_KI)),
                "pid_kd": float(getattr(self.state, "pid_kd", ui_defaults.DEFAULT_PID_KD)),
                "mpc_q": float(getattr(self.state, "mpc_q", ui_defaults.DEFAULT_MPC_Q)),
                "mpc_r": float(getattr(self.state, "mpc_r", ui_defaults.DEFAULT_MPC_R)),
                "mpc_lf": float(getattr(self.state, "mpc_lf", ui_defaults.DEFAULT_MPC_LF)),
                "mpc_ld": float(getattr(self.state, "mpc_ld", ui_defaults.DEFAULT_MPC_LD)),
                "mpc_horizon": int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)),
                "out_limit": float(getattr(self.state, "out_limit", ui_defaults.DEFAULT_OUT_LIMIT)),
                "max_vel": float(getattr(self.state, "max_vel", ui_defaults.DEFAULT_MAX_VEL)),
                "controller_sampling_rate_hz": float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                "controller_input_filter_enabled": bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                "controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                    )
                ),
                "controller_input_filter_alpha": float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                "controller_input_filter_beta": float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                "controller_input_filter_gamma": float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                "pid_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self.state, "pid_controller_input_filter_method", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                    )
                ),
                "mpc_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self.state, "mpc_controller_input_filter_method", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD", "abg"))
                    )
                ),
                "pid_controller_input_filter_alpha": float(getattr(self.state, "pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)),
                "mpc_controller_input_filter_alpha": float(getattr(self.state, "mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)),
                "pid_controller_input_filter_beta": float(getattr(self.state, "pid_controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                "mpc_controller_input_filter_beta": float(getattr(self.state, "mpc_controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA", 0.18))),
                "pid_controller_input_filter_gamma": float(getattr(self.state, "pid_controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                "mpc_controller_input_filter_gamma": float(getattr(self.state, "mpc_controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA", 0.02))),
                "pid_controller_sampling_rate_hz": float(getattr(self.state, "pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)),
                "mpc_controller_sampling_rate_hz": float(getattr(self.state, "mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)),
                "topology_prox_weight": float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)),
                "topology_dist_weight": float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)),
                "topology_balance_gain": float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)),
                "topology_cross_coupling": float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)),
                "sensor_model_strict_mode": bool(getattr(self.state, "sensor_model_strict_mode", getattr(ui_defaults, "DEFAULT_SENSOR_MODEL_STRICT_MODE", False))),
            }
            self.state.optimization_running = True
            self.state.optimization_stop_requested = False
            self.state.optimization_status = "running generation 0"
            self.state.optimization_generation = 0
            self.state.optimization_best_fitness = float("-inf")
            self.state.sensor_model_strict_mode = bool(getattr(self, "optimization_sensor_model_strict_mode", True))
            self.state.controller_input_filter_enabled = True
            self.state.optimization_generation_history.clear()
            self.state.optimization_best_history.clear()
            self.state.optimization_best_candidates = []

        _emit_progress({
            "generation": 0,
            "status": "running generation 0",
            "best_fitness": float("-inf"),
            "generation_mean": None,
            "generation_best": None,
            "done": False,
        })

        tip_sensors = self._tip_sensors_for_current_xml()
        selected_tips = self._parse_selected_tip_sensors(getattr(self, "optimization_sensor_groups_text", ""), tip_sensors)
        link_selected_tips = bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True)))
        if link_selected_tips:
            sensor_groups = [selected_tips] if selected_tips else [[]]
        else:
            sensor_groups = [[tip] for tip in selected_tips] if selected_tips else [[]]

        families = self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        scenarios = self._selected_scenario_ids(getattr(self, "optimization_scenarios_text", ""))

        young_range = self._clip_range(
            getattr(self, "optimization_young_min", ui_defaults.OPT_YOUNG_MIN),
            getattr(self, "optimization_young_max", ui_defaults.OPT_YOUNG_MAX),
            ui_defaults.OPT_YOUNG_MIN,
            ui_defaults.OPT_YOUNG_MAX,
        )
        damping_range = self._clip_range(
            getattr(self, "optimization_damping_min", ui_defaults.OPT_DAMPING_MIN),
            getattr(self, "optimization_damping_max", ui_defaults.OPT_DAMPING_MAX),
            ui_defaults.OPT_DAMPING_MIN,
            ui_defaults.OPT_DAMPING_MAX,
        )
        poisson_range = self._clip_range(
            getattr(self, "optimization_poisson_min", ui_defaults.OPT_POISSON_MIN),
            getattr(self, "optimization_poisson_max", ui_defaults.OPT_POISSON_MAX),
            ui_defaults.OPT_POISSON_MIN,
            ui_defaults.OPT_POISSON_MAX,
        )
        selected_controller_genes = self._selected_gene_set(getattr(self, "optimization_controller_genes_text", ""))
        if bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)):
            if not selected_controller_genes:
                selected_controller_genes = set(self._CONTROLLER_GENE_ORDER)
            # Keep sampling and LPF alpha in controller coevolution by default.
            selected_controller_genes.update({"controller_sampling_rate_hz", "controller_input_filter_alpha"})
            ordered_genes = [g for g in self._CONTROLLER_GENE_ORDER if g in selected_controller_genes]
            new_genes_text = ",".join(ordered_genes)
            if str(getattr(self, "optimization_controller_genes_text", "") or "") != new_genes_text:
                self.optimization_controller_genes_text = new_genes_text
                self._save_optimization_preferences()

        controller_cfg = {
            "enabled": bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)),
            "opt_genes": selected_controller_genes,
            "types": self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)),
            "pid_kp": self._clip_range(
                getattr(self, "optimization_pid_kp_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MIN),
                getattr(self, "optimization_pid_kp_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MAX),
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6),
            ),
            "pid_ki": self._clip_range(
                getattr(self, "optimization_pid_ki_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MIN),
                getattr(self, "optimization_pid_ki_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MAX),
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6),
            ),
            "pid_kd": self._clip_range(
                getattr(self, "optimization_pid_kd_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MIN),
                getattr(self, "optimization_pid_kd_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MAX),
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6),
            ),
            "mpc_q": self._clip_range(
                getattr(self, "optimization_mpc_q_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN),
                getattr(self, "optimization_mpc_q_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX),
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9),
            ),
            "mpc_r": self._clip_range(
                getattr(self, "optimization_mpc_r_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MIN),
                getattr(self, "optimization_mpc_r_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MAX),
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8),
                getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9),
            ),
            "mpc_lf": self._clip_range(
                getattr(self, "optimization_mpc_lf_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MIN),
                getattr(self, "optimization_mpc_lf_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MAX),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4),
            ),
            "mpc_ld": self._clip_range(
                getattr(self, "optimization_mpc_ld_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MIN),
                getattr(self, "optimization_mpc_ld_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MAX),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3),
            ),
            "mpc_horizon": self._clip_range(
                getattr(self, "optimization_mpc_horizon_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN),
                getattr(self, "optimization_mpc_horizon_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX),
                float(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
                float(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
            ),
            "controller_sampling_rate_hz": self._clip_range(
                getattr(self, "optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ),
                getattr(self, "optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ),
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1),
                getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0),
            ),
            "controller_input_filter_method": self._selected_input_filter_methods(
                getattr(self, "optimization_input_filter_methods_text", "")
            ),
            "controller_input_filter_alpha": self._clip_range(
                getattr(self, "optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN),
                getattr(self, "optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0),
            ),
            "controller_input_filter_beta": self._clip_range(
                getattr(self, "optimization_input_beta_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MIN", 0.0)),
                getattr(self, "optimization_input_beta_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MAX", 1.0)),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0),
            ),
            "controller_input_filter_gamma": self._clip_range(
                getattr(self, "optimization_input_gamma_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN", 0.0)),
                getattr(self, "optimization_input_gamma_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX", 1.0)),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0),
                getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0),
            ),
            "fixed": self._load_optimization_fixed_defaults(),
            "fixed_manual": {
                "controller_type": str(baseline.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)),
                "pid_kp": float(baseline.get("pid_kp", ui_defaults.DEFAULT_PID_KP)),
                "pid_ki": float(baseline.get("pid_ki", ui_defaults.DEFAULT_PID_KI)),
                "pid_kd": float(baseline.get("pid_kd", ui_defaults.DEFAULT_PID_KD)),
                "mpc_q": float(baseline.get("mpc_q", ui_defaults.DEFAULT_MPC_Q)),
                "mpc_r": float(baseline.get("mpc_r", ui_defaults.DEFAULT_MPC_R)),
                "mpc_lf": float(baseline.get("mpc_lf", ui_defaults.DEFAULT_MPC_LF)),
                "mpc_ld": float(baseline.get("mpc_ld", ui_defaults.DEFAULT_MPC_LD)),
                "mpc_horizon": int(baseline.get("mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)),
                "controller_sampling_rate_hz": float(baseline.get("controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                "controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        baseline.get("controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                    )
                ),
                "controller_input_filter_alpha": float(baseline.get("controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                "controller_input_filter_beta": float(baseline.get("controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                "controller_input_filter_gamma": float(baseline.get("controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
            },
        }
        material_mode = self._selected_material_mode(getattr(self, "optimization_material_mode", "continuous"))
        material_tip_body = self._selected_optimization_material_body_type()
        material_profiles = self._selected_material_presets(getattr(self, "optimization_material_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "")))
        object_material_presets = self._selected_object_material_presets(getattr(self, "optimization_object_material_presets_text", ""))
        with self.state.lock:
            fixed_object_material_preset = str(
                ui_defaults.canonical_object_material_preset(
                    getattr(self.state, "grasped_object_material_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
                )
            )
        fixed_material_profile = sensor_defaults.canonical_tip_material_profile(
            getattr(self, "optimization_material_fixed_family", (material_profiles[0] if material_profiles else sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))
        )
        material_cfg = {
            "enabled": bool(getattr(self, "optimization_coevolve_material", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True))),
            "mode": material_mode,
            "tip_body": material_tip_body,
            "presets": list(material_profiles),
            "object_presets": list(object_material_presets),
            "fixed_profile": fixed_material_profile,
            "fixed_object_preset": fixed_object_material_preset,
            "fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
            "fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
            "fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
        }

        evolution_spec = self._optimization_evolution_spec(
            sensor_groups=sensor_groups,
            families=families,
            scenarios=scenarios,
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
        )
        evolution_category_counts = {
            str(param): {str(category): 0 for category in list(categories or [])}
            for param, categories in dict(evolution_spec.get("categorical_values", {}) or {}).items()
        }
        evaluated_individuals = 0

        with self.state.lock:
            maxlen = int(getattr(self.state.optimization_generation_history, "maxlen", 500) or 500)
            self.state.optimization_individual_index_history = collections.deque(maxlen=maxlen)
            self.state.optimization_evolved_numeric_history = {
                str(k): collections.deque(maxlen=maxlen)
                for k in dict(evolution_spec.get("numeric_bounds", {}) or {}).keys()
            }
            self.state.optimization_evolved_categorical_fraction_history = {
                str(param): {
                    str(category): collections.deque(maxlen=maxlen)
                    for category in list(categories or [])
                }
                for param, categories in dict(evolution_spec.get("categorical_values", {}) or {}).items()
            }

        pop_size = int(np.clip(
            int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            ui_defaults.OPTIMIZATION_POPULATION_SIZE_MIN,
            ui_defaults.OPTIMIZATION_POPULATION_SIZE_MAX,
        ))
        generations = int(np.clip(
            int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)),
            ui_defaults.OPTIMIZATION_GENERATIONS_MIN,
            ui_defaults.OPTIMIZATION_GENERATIONS_MAX,
        ))
        elite_count = int(np.clip(
            int(getattr(self, "optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)),
            ui_defaults.OPTIMIZATION_ELITE_COUNT_MIN,
            pop_size,
        ))
        optimization_algorithm = self._selected_optimization_algorithm(
            getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite"))
        )

        population = [
            self._random_candidate(rng, sensor_groups, families, scenarios, young_range, damping_range, poisson_range, material_cfg, controller_cfg)
            for _ in range(pop_size)
        ]

        global_scored = []
        cma_state = {}
        failed_exc = None
        try:
            for gen_idx in range(1, generations + 1):
                with self.state.lock:
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        break
                    self.state.optimization_generation = gen_idx
                    self.state.optimization_status = f"running generation {gen_idx}/{generations}"

                scored = []
                for candidate in population:
                    with self.state.lock:
                        if bool(getattr(self.state, "optimization_stop_requested", False)):
                            break
                    fitness, metrics = self._evaluate_candidate(
                        candidate,
                        baseline["sensor_model_overrides"],
                        scenario_pool=scenarios,
                        rng=rng,
                    )
                    row_candidate = dict(candidate)
                    eval_scenario = str(dict(metrics or {}).get("eval_scenario_id", "") or "")
                    if eval_scenario:
                        row_candidate["scenario_id"] = eval_scenario
                    row = {
                        "candidate": row_candidate,
                        "fitness": float(fitness),
                        "metrics": dict(metrics or {}),
                        "generation": gen_idx,
                    }
                    scored.append(row)
                    global_scored.append(row)
                    evaluated_individuals = self._record_optimization_individual_evolution(
                        dict(candidate),
                        evolution_spec,
                        evolution_category_counts,
                        evaluated_individuals,
                    )

                if not scored:
                    break

                scored.sort(key=lambda r: float(r.get("fitness", float("-inf"))), reverse=True)
                generation_best = float(scored[0]["fitness"])
                generation_mean = float(np.mean([float(r["fitness"]) for r in scored]))

                with self.state.lock:
                    self.state.optimization_generation_history.append(float(generation_mean))
                    prev_best = float(getattr(self.state, "optimization_best_fitness", float("-inf")))
                    new_best = max(prev_best, generation_best)
                    self.state.optimization_best_fitness = float(new_best)
                    self.state.optimization_best_history.append(float(new_best))

                _emit_progress({
                    "generation": int(gen_idx),
                    "generations": int(generations),
                    "generation_mean": float(generation_mean),
                    "generation_best": float(generation_best),
                    "best_fitness": float(new_best),
                    "status": f"running generation {gen_idx}/{generations}",
                    "done": False,
                })

                elites = [dict(item["candidate"]) for item in scored[:elite_count]]
                if optimization_algorithm == "cmaes_cov":
                    next_population = self._cmaes_next_population(
                        rng,
                        scored,
                        pop_size,
                        elite_count,
                        sensor_groups,
                        families,
                        scenarios,
                        young_range,
                        damping_range,
                        poisson_range,
                        material_cfg,
                        controller_cfg,
                        cma_state,
                    )
                else:
                    next_population = [dict(c) for c in elites]
                    while len(next_population) < pop_size:
                        parent = dict(rng.choice(elites))
                        child = self._mutate_candidate(
                            rng,
                            parent,
                            sensor_groups,
                            families,
                            scenarios,
                            young_range,
                            damping_range,
                            poisson_range,
                            material_cfg,
                            controller_cfg,
                        )
                        next_population.append(child)
                population = next_population

            global_scored.sort(key=lambda r: float(r.get("fitness", float("-inf"))), reverse=True)
            top_candidates = global_scored[: int(ui_defaults.OPTIMIZATION_RESULT_TOP_K)]

            with self.state.lock:
                self.state.optimization_best_candidates = [
                    {
                        "candidate": dict(row.get("candidate", {}) or {}),
                        "fitness": float(row.get("fitness", float("-inf"))),
                        "metrics": dict(row.get("metrics", {}) or {}),
                        "generation": int(row.get("generation", 0) or 0),
                    }
                    for row in top_candidates
                ]

            result_name = str(getattr(self, "optimization_result_name", "") or "").strip()
            payload = {
                "run_config": {
                    "sensor_groups": sensor_groups,
                    "selected_tips": list(selected_tips),
                    "link_selected_tips": bool(link_selected_tips),
                    "families": families,
                    "scenarios": scenarios,
                    "population_size": pop_size,
                    "generations": generations,
                    "eval_duration_s": float(sum(self._scenario_eval_budget_s(s) for s in scenarios)),
                    "eval_duration_mode": "scenario_end_time",
                    "mutation_std_ratio": float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)),
                    "elite_count": elite_count,
                    "algorithm": str(optimization_algorithm),
                    "use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
                    "fitness": {
                        "error_weight": float(getattr(self, "optimization_fitness_error_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT", 1.0))),
                        "ideal_input_similarity_weight": float(getattr(self, "optimization_fitness_ideal_input_similarity_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT", 0.35))),
                        "overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
                        "stability_weight": float(getattr(self, "optimization_fitness_stability_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT", 0.20))),
                        "command_effort_weight": float(getattr(self, "optimization_fitness_command_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT", 0.05))),
                        "warmup_ratio": float(getattr(self, "optimization_fitness_warmup_ratio", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_RATIO", 0.30))),
                        "warmup_cap_s": float(getattr(self, "optimization_fitness_warmup_cap_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_CAP_S", 0.35))),
                    },
                    "covariance_es": {
                        "step_scale": float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
                        "mean_lr": float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
                        "cov_lr": float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
                        "elite_frac": float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
                        "cov_reg": float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
                        "category_mutation_prob": float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
                    },
                    "ranges": {
                        "young": [float(young_range[0]), float(young_range[1])],
                        "damping": [float(damping_range[0]), float(damping_range[1])],
                        "poisson": [float(poisson_range[0]), float(poisson_range[1])],
                    },
                    "material_coevolution": {
                        "enabled": bool(material_cfg.get("enabled", True)),
                        "mode": str(material_cfg.get("mode", "continuous")),
                        "presets": list(material_profiles),
                        "fixed_profile": str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)),
                        "fixed_continuous": {
                            "young": float(material_cfg.get("fixed_young", ui_defaults.OPT_YOUNG_MIN)),
                            "damping": float(material_cfg.get("fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
                            "poisson": float(material_cfg.get("fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
                        },
                    },
                    "controller_coevolution": {
                        "enabled": bool(controller_cfg.get("enabled", False)),
                        "optimized_genes": sorted(list(controller_cfg.get("opt_genes", set()))),
                        "types": list(controller_cfg.get("types", [])),
                        "ranges": {
                            "pid_kp": [float(controller_cfg["pid_kp"][0]), float(controller_cfg["pid_kp"][1])],
                            "pid_ki": [float(controller_cfg["pid_ki"][0]), float(controller_cfg["pid_ki"][1])],
                            "pid_kd": [float(controller_cfg["pid_kd"][0]), float(controller_cfg["pid_kd"][1])],
                            "mpc_q": [float(controller_cfg["mpc_q"][0]), float(controller_cfg["mpc_q"][1])],
                            "mpc_r": [float(controller_cfg["mpc_r"][0]), float(controller_cfg["mpc_r"][1])],
                            "mpc_lf": [float(controller_cfg["mpc_lf"][0]), float(controller_cfg["mpc_lf"][1])],
                            "mpc_ld": [float(controller_cfg["mpc_ld"][0]), float(controller_cfg["mpc_ld"][1])],
                            "mpc_horizon": [int(controller_cfg["mpc_horizon"][0]), int(controller_cfg["mpc_horizon"][1])],
                            "controller_sampling_rate_hz": [float(controller_cfg["controller_sampling_rate_hz"][0]), float(controller_cfg["controller_sampling_rate_hz"][1])],
                            "controller_input_filter_method": [
                                str(ui_defaults.canonical_input_filter_method(v))
                                for v in list(controller_cfg.get("controller_input_filter_method", []))
                            ],
                            "controller_input_filter_alpha": [float(controller_cfg["controller_input_filter_alpha"][0]), float(controller_cfg["controller_input_filter_alpha"][1])],
                            "controller_input_filter_beta": [float(controller_cfg["controller_input_filter_beta"][0]), float(controller_cfg["controller_input_filter_beta"][1])],
                            "controller_input_filter_gamma": [float(controller_cfg["controller_input_filter_gamma"][0]), float(controller_cfg["controller_input_filter_gamma"][1])],
                        },
                        "fixed_values": dict(controller_cfg.get("fixed", {})),
                    },
                },
                "best_candidates": [
                    {
                        "candidate": dict(row.get("candidate", {}) or {}),
                        "fitness": float(row.get("fitness", float("-inf"))),
                        "metrics": dict(row.get("metrics", {}) or {}),
                        "generation": int(row.get("generation", 0) or 0),
                    }
                    for row in top_candidates
                ],
                "generation_mean_fitness": [float(v) for v in list(getattr(self.state, "optimization_generation_history", []))],
                "generation_best_fitness": [float(v) for v in list(getattr(self.state, "optimization_best_history", []))],
            }
            self.state.save_optimization_result(result_name, payload)

            with self.state.lock:
                stopped = bool(getattr(self.state, "optimization_stop_requested", False))
                if stopped:
                    self.state.optimization_status = "stopped by user"
                elif top_candidates:
                    self.state.optimization_status = f"finished | best={float(top_candidates[0]['fitness']):.4f}"
                else:
                    self.state.optimization_status = "finished | no candidates"

            with self.state.lock:
                _final_status = str(getattr(self.state, "optimization_status", "idle") or "idle")
                _final_generation = int(getattr(self.state, "optimization_generation", 0) or 0)
                _final_best = float(getattr(self.state, "optimization_best_fitness", float("-inf")))
            _emit_progress({
                "generation": _final_generation,
                "generations": int(generations),
                "best_fitness": _final_best,
                "status": _final_status,
                "done": True,
            })

        except Exception as exc:
            failed_exc = exc
            with self.state.lock:
                self.state.optimization_status = f"failed: {exc}"

            with self.state.lock:
                _failed_generation = int(getattr(self.state, "optimization_generation", 0) or 0)
                _failed_best = float(getattr(self.state, "optimization_best_fitness", float("-inf")))
                _failed_status = str(getattr(self.state, "optimization_status", "failed") or "failed")
            _emit_progress({
                "generation": _failed_generation,
                "generations": int(generations),
                "best_fitness": _failed_best,
                "status": _failed_status,
                "done": True,
            })

        finally:
            with self.state.lock:
                self.state.sensor_model_overrides = dict(baseline["sensor_model_overrides"])
                self.state.scenario_id = str(baseline["scenario_id"])
                self.state.grasped_object_material_preset = str(
                    ui_defaults.canonical_object_material_preset(
                        baseline.get("grasped_object_material_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
                    )
                )
                self.state.grasped_object_material_override_params = dict(
                    baseline.get("grasped_object_material_override_params", {}) or {}
                )
                self.state.target_force = float(baseline["target_force"])
                self.state.controller_type = str(baseline["controller_type"])
                self.state.pid_kp = float(baseline["pid_kp"])
                self.state.pid_ki = float(baseline["pid_ki"])
                self.state.pid_kd = float(baseline["pid_kd"])
                self.state.mpc_q = float(baseline["mpc_q"])
                self.state.mpc_r = float(baseline["mpc_r"])
                self.state.mpc_lf = float(baseline["mpc_lf"])
                self.state.mpc_ld = float(baseline["mpc_ld"])
                self.state.mpc_horizon = int(baseline["mpc_horizon"])
                self.state.out_limit = float(baseline["out_limit"])
                self.state.max_vel = float(baseline["max_vel"])
                self.state.controller_sampling_rate_hz = float(baseline["controller_sampling_rate_hz"])
                self.state.controller_input_filter_enabled = bool(baseline["controller_input_filter_enabled"])
                self.state.controller_input_filter_method = str(
                    ui_defaults.canonical_input_filter_method(
                        baseline.get("controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                    )
                )
                self.state.controller_input_filter_alpha = float(baseline["controller_input_filter_alpha"])
                self.state.controller_input_filter_beta = float(baseline.get("controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10)))
                self.state.controller_input_filter_gamma = float(baseline.get("controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01)))
                self.state.pid_controller_input_filter_method = str(
                    ui_defaults.canonical_input_filter_method(
                        baseline.get("pid_controller_input_filter_method", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                    )
                )
                self.state.mpc_controller_input_filter_method = str(
                    ui_defaults.canonical_input_filter_method(
                        baseline.get("mpc_controller_input_filter_method", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD", "abg"))
                    )
                )
                self.state.pid_controller_input_filter_alpha = float(baseline.get("pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA))
                self.state.mpc_controller_input_filter_alpha = float(baseline.get("mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA))
                self.state.pid_controller_input_filter_beta = float(baseline.get("pid_controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA", 0.10)))
                self.state.mpc_controller_input_filter_beta = float(baseline.get("mpc_controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA", 0.18)))
                self.state.pid_controller_input_filter_gamma = float(baseline.get("pid_controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA", 0.01)))
                self.state.mpc_controller_input_filter_gamma = float(baseline.get("mpc_controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA", 0.02)))
                self.state.pid_controller_sampling_rate_hz = float(baseline.get("pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ))
                self.state.mpc_controller_sampling_rate_hz = float(baseline.get("mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ))
                self.state.topology_prox_weight = float(baseline["topology_prox_weight"])
                self.state.topology_dist_weight = float(baseline["topology_dist_weight"])
                self.state.topology_balance_gain = float(baseline["topology_balance_gain"])
                self.state.topology_cross_coupling = float(baseline["topology_cross_coupling"])
                self.state.sensor_model_strict_mode = bool(baseline["sensor_model_strict_mode"])
                self.state.optimization_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
                self.state.optimization_running = False
                self.state.optimization_stop_requested = False

            self._request_worker_reset()

        if failed_exc is not None and bool(raise_on_failure):
            raise failed_exc

    def _start_optimization(self, sender=None, app_data=None, user_data=None):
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

        self._capture_optimization_current_run_params(headless=False)

        self.optimization_worker_thread = threading.Thread(
            target=self._run_optimization_worker,
            daemon=True,
            name="OptimizationWorker",
        )
        self.optimization_worker_thread.start()

    def _stop_optimization(self, sender=None, app_data=None, user_data=None):
        headless_active = False
        primary = getattr(self, "optimization_headless_process", None)
        if primary is not None and primary.poll() is None:
            headless_active = True
        if not headless_active:
            for p in list(getattr(self, "optimization_headless_processes", []) or []):
                if p is not None and p.poll() is None:
                    headless_active = True
                    break

        if headless_active:
            self._terminate_headless_optimizations(wait_s=1.0, status_text="headless stopped by user")

        with self.state.lock:
            self.state.optimization_stop_requested = True
            if headless_active:
                self.state.optimization_status = "headless stopped by user"
            else:
                self.state.optimization_status = "stop requested"
            self.state.optimization_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)

    def _reset_optimization_profile_defaults(self, sender=None, app_data=None, user_data=None):
        self.optimization_sensor_groups_text = ""
        self.optimization_link_selected_tips = bool(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))
        self.optimization_sensor_families_text = "ideal, N1"
        self.optimization_scenarios_text = ""
        self.optimization_pop_size = int(ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)
        self.optimization_generations = int(ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)
        self.optimization_eval_duration_s = float(ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S)
        self.optimization_mutation_std_ratio = float(ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)
        self.optimization_elite_count = int(ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)
        self.optimization_young_min = float(ui_defaults.OPT_YOUNG_MIN)
        self.optimization_young_max = float(ui_defaults.OPT_YOUNG_MAX)
        self.optimization_damping_min = float(ui_defaults.OPT_DAMPING_MIN)
        self.optimization_damping_max = float(ui_defaults.OPT_DAMPING_MAX)
        self.optimization_poisson_min = float(ui_defaults.OPT_POISSON_MIN)
        self.optimization_poisson_max = float(ui_defaults.OPT_POISSON_MAX)
        self.optimization_coevolve_material = bool(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True))
        self.optimization_material_mode = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_MODE", "continuous"))
        self.optimization_material_backend_body_type = str(sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        self.optimization_material_presets_text = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch"))
        self.optimization_object_material_presets_text = ", ".join(
            [str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))]
        )
        self.optimization_material_fixed_family = str(sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)
        self.optimization_material_fixed_young = float(ui_defaults.OPT_YOUNG_MIN)
        self.optimization_material_fixed_damping = float(ui_defaults.OPT_DAMPING_MIN)
        self.optimization_material_fixed_poisson = float(ui_defaults.OPT_POISSON_MIN)
        self.optimization_coevolve_controller = bool(ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)
        self.optimization_controller_genes_text = (
            "controller_type,pid_kp,pid_ki,pid_kd,"
            "mpc_q,mpc_r,mpc_lf,mpc_ld,mpc_horizon,"
            "controller_sampling_rate_hz,controller_input_filter_alpha,"
            "controller_input_filter_method,controller_input_filter_beta,controller_input_filter_gamma"
        )
        self.optimization_use_current_values_for_fixed = True
        self.optimization_controller_types_text = str(ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)
        self.optimization_input_filter_methods_text = ", ".join(
            [
                str(ui_defaults.canonical_input_filter_method(v))
                for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg")))
            ]
        )
        self.optimization_pid_kp_min = float(ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MIN)
        self.optimization_pid_kp_max = float(ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MAX)
        self.optimization_pid_ki_min = float(ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MIN)
        self.optimization_pid_ki_max = float(ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MAX)
        self.optimization_pid_kd_min = float(ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MIN)
        self.optimization_pid_kd_max = float(ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MAX)
        self.optimization_mpc_q_min = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN)
        self.optimization_mpc_q_max = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX)
        self.optimization_mpc_r_min = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MIN)
        self.optimization_mpc_r_max = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MAX)
        self.optimization_mpc_lf_min = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MIN)
        self.optimization_mpc_lf_max = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MAX)
        self.optimization_mpc_ld_min = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MIN)
        self.optimization_mpc_ld_max = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MAX)
        self.optimization_mpc_horizon_min = int(ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN)
        self.optimization_mpc_horizon_max = int(ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX)
        self.optimization_ctrl_rate_min_hz = float(ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ)
        self.optimization_ctrl_rate_max_hz = float(ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ)
        self.optimization_input_alpha_min = float(ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN)
        self.optimization_input_alpha_max = float(ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX)
        self.optimization_input_beta_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MIN", 0.0))
        self.optimization_input_beta_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MAX", 1.0))
        self.optimization_input_gamma_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN", 0.0))
        self.optimization_input_gamma_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX", 1.0))
        self.optimization_result_name = ""
        self.optimization_run_headless = False
        self.optimization_sensor_model_strict_mode = True
        self.optimization_runtime_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
        self.optimization_use_noisy_measurement = bool(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))
        self.optimization_algorithm = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite"))
        self.optimization_cma_step_scale = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))
        self.optimization_cma_mean_lr = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))
        self.optimization_cma_cov_lr = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))
        self.optimization_cma_elite_frac = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))
        self.optimization_cma_cov_reg = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))
        self.optimization_cma_category_mutation_prob = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))
        self.optimization_fitness_error_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT", 1.0))
        self.optimization_fitness_ideal_input_similarity_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT", 0.35))
        self.optimization_fitness_overshoot_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))
        self.optimization_fitness_stability_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT", 0.20))
        self.optimization_fitness_command_effort_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT", 0.05))
        self.optimization_fitness_warmup_ratio = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_RATIO", 0.30))
        self.optimization_fitness_warmup_cap_s = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_CAP_S", 0.35))
        self.optimization_current_run_params = {}

        self._save_optimization_preferences()
        if hasattr(self, "_sync_ui_from_state"):
            self._sync_ui_from_state()

    def _build_headless_optimization_payload(self):
        payload = {
            "optimization_sensor_groups_text": str(getattr(self, "optimization_sensor_groups_text", "") or ""),
            "optimization_link_selected_tips": bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))),
            "optimization_sensor_families_text": str(getattr(self, "optimization_sensor_families_text", "") or ""),
            "optimization_scenarios_text": str(getattr(self, "optimization_scenarios_text", "") or ""),
            "optimization_pop_size": int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            "optimization_generations": int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)),
            "optimization_eval_duration_s": float(getattr(self, "optimization_eval_duration_s", ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S)),
            "optimization_mutation_std_ratio": float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)),
            "optimization_elite_count": int(getattr(self, "optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)),
            "optimization_young_min": float(getattr(self, "optimization_young_min", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_young_max": float(getattr(self, "optimization_young_max", ui_defaults.OPT_YOUNG_MAX)),
            "optimization_damping_min": float(getattr(self, "optimization_damping_min", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_damping_max": float(getattr(self, "optimization_damping_max", ui_defaults.OPT_DAMPING_MAX)),
            "optimization_poisson_min": float(getattr(self, "optimization_poisson_min", ui_defaults.OPT_POISSON_MIN)),
            "optimization_poisson_max": float(getattr(self, "optimization_poisson_max", ui_defaults.OPT_POISSON_MAX)),
            "optimization_coevolve_material": bool(getattr(self, "optimization_coevolve_material", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True))),
            "optimization_material_mode": str(getattr(self, "optimization_material_mode", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_MODE", "continuous")) or "continuous"),
            "optimization_material_backend_body_type": str(self._selected_optimization_material_body_type()),
            "optimization_material_presets_text": str(getattr(self, "optimization_material_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch")) or ""),
            "optimization_object_material_presets_text": str(
                getattr(
                    self,
                    "optimization_object_material_presets_text",
                    ", ".join([str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))]),
                )
                or ""
            ),
            "optimization_material_fixed_family": str(getattr(self, "optimization_material_fixed_family", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE) or sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE),
            "optimization_material_fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_material_fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_material_fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
            "optimization_coevolve_controller": bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)),
            "optimization_controller_genes_text": str(getattr(self, "optimization_controller_genes_text", "") or ""),
            "optimization_use_current_values_for_fixed": bool(getattr(self, "optimization_use_current_values_for_fixed", True)),
            "optimization_controller_types_text": str(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)),
            "optimization_pid_kp_min": float(getattr(self, "optimization_pid_kp_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MIN)),
            "optimization_pid_kp_max": float(getattr(self, "optimization_pid_kp_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MAX)),
            "optimization_pid_ki_min": float(getattr(self, "optimization_pid_ki_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MIN)),
            "optimization_pid_ki_max": float(getattr(self, "optimization_pid_ki_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MAX)),
            "optimization_pid_kd_min": float(getattr(self, "optimization_pid_kd_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MIN)),
            "optimization_pid_kd_max": float(getattr(self, "optimization_pid_kd_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MAX)),
            "optimization_mpc_q_min": float(getattr(self, "optimization_mpc_q_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN)),
            "optimization_mpc_q_max": float(getattr(self, "optimization_mpc_q_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX)),
            "optimization_mpc_r_min": float(getattr(self, "optimization_mpc_r_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MIN)),
            "optimization_mpc_r_max": float(getattr(self, "optimization_mpc_r_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MAX)),
            "optimization_mpc_lf_min": float(getattr(self, "optimization_mpc_lf_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MIN)),
            "optimization_mpc_lf_max": float(getattr(self, "optimization_mpc_lf_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MAX)),
            "optimization_mpc_ld_min": float(getattr(self, "optimization_mpc_ld_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MIN)),
            "optimization_mpc_ld_max": float(getattr(self, "optimization_mpc_ld_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MAX)),
            "optimization_mpc_horizon_min": int(getattr(self, "optimization_mpc_horizon_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN)),
            "optimization_mpc_horizon_max": int(getattr(self, "optimization_mpc_horizon_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX)),
            "optimization_ctrl_rate_min_hz": float(getattr(self, "optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ)),
            "optimization_ctrl_rate_max_hz": float(getattr(self, "optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ)),
            "optimization_input_alpha_min": float(getattr(self, "optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN)),
            "optimization_input_alpha_max": float(getattr(self, "optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX)),
            "optimization_input_beta_min": float(getattr(self, "optimization_input_beta_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MIN", 0.0))),
            "optimization_input_beta_max": float(getattr(self, "optimization_input_beta_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MAX", 1.0))),
            "optimization_input_gamma_min": float(getattr(self, "optimization_input_gamma_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN", 0.0))),
            "optimization_input_gamma_max": float(getattr(self, "optimization_input_gamma_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX", 1.0))),
            "optimization_result_name": str(getattr(self, "optimization_result_name", "") or ""),
            "optimization_run_headless": bool(getattr(self, "optimization_run_headless", False)),
            "optimization_sensor_model_strict_mode": bool(getattr(self, "optimization_sensor_model_strict_mode", True)),
            "optimization_runtime_speed_scale": float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
            "optimization_use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
            "optimization_algorithm": str(getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite")) or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga_elite")),
            "optimization_cma_step_scale": float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
            "optimization_cma_mean_lr": float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
            "optimization_cma_cov_lr": float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
            "optimization_cma_elite_frac": float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
            "optimization_cma_cov_reg": float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
            "optimization_cma_category_mutation_prob": float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
            "optimization_fitness_error_weight": float(getattr(self, "optimization_fitness_error_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT", 1.0))),
            "optimization_fitness_ideal_input_similarity_weight": float(getattr(self, "optimization_fitness_ideal_input_similarity_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT", 0.35))),
            "optimization_fitness_overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            "optimization_fitness_stability_weight": float(getattr(self, "optimization_fitness_stability_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT", 0.20))),
            "optimization_fitness_command_effort_weight": float(getattr(self, "optimization_fitness_command_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT", 0.05))),
            "optimization_fitness_warmup_ratio": float(getattr(self, "optimization_fitness_warmup_ratio", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_RATIO", 0.30))),
            "optimization_fitness_warmup_cap_s": float(getattr(self, "optimization_fitness_warmup_cap_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_CAP_S", 0.35))),
        }
        with self.state.lock:
            payload["active_profile"] = str(getattr(self.state, "active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME) or ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME)
            payload["controller_type"] = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            payload["target_force"] = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
        return payload

    def _sync_headless_progress_into_state(self, payload):
        if not isinstance(payload, dict):
            return

        generation = int(payload.get("generation", 0) or 0)
        best_fitness = float(payload.get("best_fitness", float("-inf")))
        status = str(payload.get("status", "") or "")
        mean_hist_raw = payload.get("generation_mean_history", [])
        best_hist_raw = payload.get("generation_best_history", [])

        mean_hist = []
        if isinstance(mean_hist_raw, list):
            mean_hist = [float(v) for v in mean_hist_raw]
        best_hist = []
        if isinstance(best_hist_raw, list):
            best_hist = [float(v) for v in best_hist_raw]

        with self.state.lock:
            self.state.optimization_generation = int(max(0, generation))
            self.state.optimization_best_fitness = float(best_fitness)
            if status:
                self.state.optimization_status = status
            if mean_hist:
                self.state.optimization_generation_history.clear()
                self.state.optimization_generation_history.extend(mean_hist)
            if best_hist:
                self.state.optimization_best_history.clear()
                self.state.optimization_best_history.extend(best_hist)

    def _register_headless_process(self, process):
        processes = list(getattr(self, "optimization_headless_processes", []) or [])
        alive = [p for p in processes if (p is not None and p.poll() is None)]
        alive.append(process)
        self.optimization_headless_processes = alive

    def _unregister_headless_process(self, process):
        processes = list(getattr(self, "optimization_headless_processes", []) or [])
        filtered = []
        for p in processes:
            if p is None:
                continue
            if p is process:
                continue
            if p.poll() is None:
                filtered.append(p)
        self.optimization_headless_processes = filtered

    def _terminate_headless_optimizations(self, wait_s=1.0, status_text="headless terminated on exit"):
        active = []
        seen = set()

        primary = getattr(self, "optimization_headless_process", None)
        if primary is not None and primary.poll() is None:
            pid = int(getattr(primary, "pid", -1) or -1)
            if pid > 0 and pid not in seen:
                seen.add(pid)
                active.append(primary)

        for p in list(getattr(self, "optimization_headless_processes", []) or []):
            if p is None or p.poll() is not None:
                continue
            pid = int(getattr(p, "pid", -1) or -1)
            if pid > 0 and pid not in seen:
                seen.add(pid)
                active.append(p)

        if not active:
            self.optimization_headless_process = None
            self.optimization_headless_processes = []
            self.optimization_headless_monitor_thread = None
            return

        group_ids = []
        group_seen = set()
        if os.name != "nt":
            for p in active:
                try:
                    pgid = int(os.getpgid(int(getattr(p, "pid", -1) or -1)))
                except Exception:
                    pgid = -1
                if pgid > 0 and pgid not in group_seen:
                    group_seen.add(pgid)
                    group_ids.append(pgid)

        # On POSIX, terminate whole process groups first to avoid orphan child processes.
        if os.name != "nt" and group_ids:
            for pgid in group_ids:
                try:
                    os.killpg(pgid, signal.SIGTERM)
                except Exception:
                    pass

        for p in active:
            try:
                p.terminate()
            except Exception:
                pass

        deadline = time.time() + float(max(0.0, wait_s))
        for p in active:
            remaining = deadline - time.time()
            if remaining <= 0.0:
                break
            try:
                p.wait(timeout=remaining)
            except Exception:
                pass

        for p in active:
            if p.poll() is None:
                try:
                    p.kill()
                except Exception:
                    pass

        if os.name != "nt" and group_ids:
            for pgid in group_ids:
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except Exception:
                    pass

        self.optimization_headless_process = None
        self.optimization_headless_processes = []
        self.optimization_headless_monitor_thread = None

        with self.state.lock:
            self.state.optimization_running = False
            self.state.optimization_stop_requested = False
            self.state.optimization_status = str(status_text)

    def _monitor_headless_optimization_process(self, process, progress_path):
        progress_path = Path(progress_path)
        last_progress_mtime_ns = -1

        while True:
            if progress_path.exists():
                try:
                    mtime_ns = int(progress_path.stat().st_mtime_ns)
                except Exception:
                    mtime_ns = -1
                if mtime_ns > last_progress_mtime_ns:
                    last_progress_mtime_ns = mtime_ns
                    try:
                        with progress_path.open("r", encoding="utf-8") as f:
                            payload = json.load(f)
                        self._sync_headless_progress_into_state(payload)
                    except Exception:
                        pass

            if process.poll() is not None:
                break
            time.sleep(0.2)

        if progress_path.exists():
            try:
                with progress_path.open("r", encoding="utf-8") as f:
                    payload = json.load(f)
                self._sync_headless_progress_into_state(payload)
            except Exception:
                pass

        exit_code = int(process.returncode if process.returncode is not None else 0)
        with self.state.lock:
            status = str(getattr(self.state, "optimization_status", "") or "")
            if exit_code != 0:
                self.state.optimization_status = f"headless failed (exit {exit_code})"
            elif not status or status.startswith("headless started"):
                self.state.optimization_status = "headless finished"
            self.state.optimization_running = False
            self.state.optimization_stop_requested = False

        self._unregister_headless_process(process)
        self.optimization_headless_process = None
        self.optimization_headless_monitor_thread = None

    def _launch_headless_optimization_all_robots(self, sender=None, app_data=None, user_data=None):
        config_payload = self._build_headless_optimization_payload()
        out_dir = self.state._optimization_results_dir()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        config_path = out_dir / f"headless_opt_config_{stamp}.json"
        progress_path = out_dir / f"headless_opt_progress_{stamp}.json"
        with config_path.open("w", encoding="utf-8") as f:
            json.dump(config_payload, f, indent=2)

        repo_root = Path(__file__).resolve().parents[5]
        script_path = repo_root / "run" / "optimization" / "run_headless_optimization.py"
        cmd = [
            sys.executable,
            str(script_path),
            "--config",
            str(config_path),
            "--all-xml",
            "--progress-file",
            str(progress_path),
        ]

        with self.state.lock:
            self.state.optimization_running = True
            self.state.optimization_stop_requested = False
            self.state.optimization_generation = 0
            self.state.optimization_best_fitness = float("-inf")
            self.state.optimization_generation_history.clear()
            self.state.optimization_best_history.clear()
            self.state.optimization_status = f"headless started: {script_path.name}"

        popen_kwargs = {"cwd": str(repo_root)}
        if os.name != "nt":
            popen_kwargs["start_new_session"] = True

        try:
            process = subprocess.Popen(cmd, **popen_kwargs)
        except Exception as exc:
            with self.state.lock:
                self.state.optimization_status = f"headless launch failed: {exc}"
                self.state.optimization_running = False
            return

        self._register_headless_process(process)
        self.optimization_headless_process = process
        self.optimization_headless_monitor_thread = threading.Thread(
            target=self._monitor_headless_optimization_process,
            args=(process, progress_path),
            daemon=True,
            name="HeadlessOptimizationMonitor",
        )
        self.optimization_headless_monitor_thread.start()

    def _apply_selected_best_candidate(self, sender=None, app_data=None, user_data=None):
        selected = str(getattr(self, "optimization_selected_best_candidate", "") or "")
        row = dict(getattr(self, "optimization_best_candidate_map", {}).get(selected, {}) or {})
        candidate = dict(row.get("candidate", {}) or {})
        if not candidate:
            return

        with self.state.lock:
            baseline_overrides = {
                str(k): dict(v)
                for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }

        self._apply_candidate_to_runtime(candidate, baseline_overrides, use_ui_reset=True)
        self._sync_ui_from_state()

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

        with self.state.lock:
            self.state.optimization_best_candidates = normalized[: int(ui_defaults.OPTIMIZATION_RESULT_TOP_K)]
            self.state.optimization_status = f"loaded {selected}"

        self._sync_optimization_best_candidate_combo()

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

    def _optimization_current_sim_params_text(self):
        with self.state.lock:
            scenario_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            target_force = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
            controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            pid_kp = float(getattr(self.state, "pid_kp", ui_defaults.DEFAULT_PID_KP))
            pid_ki = float(getattr(self.state, "pid_ki", ui_defaults.DEFAULT_PID_KI))
            pid_kd = float(getattr(self.state, "pid_kd", ui_defaults.DEFAULT_PID_KD))
            mpc_q = float(getattr(self.state, "mpc_q", ui_defaults.DEFAULT_MPC_Q))
            mpc_r = float(getattr(self.state, "mpc_r", ui_defaults.DEFAULT_MPC_R))
            mpc_lf = float(getattr(self.state, "mpc_lf", ui_defaults.DEFAULT_MPC_LF))
            mpc_ld = float(getattr(self.state, "mpc_ld", ui_defaults.DEFAULT_MPC_LD))
            mpc_horizon = int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON))
            ctrl_rate_hz = float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ))
            input_method = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                )
            )
            input_alpha = float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA))
            input_beta = float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10)))
            input_gamma = float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01)))
            input_filter_enabled = bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            dbg = dict(getattr(self.state, "debug_info", {}) or {})
            overrides = {
                str(k): dict(v)
                for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }

        active_filter_enabled = bool(dbg.get("controller_input_filter_enabled", input_filter_enabled))
        active_filter_method = str(
            ui_defaults.canonical_input_filter_method(
                dbg.get("controller_input_filter_method", input_method)
            )
        )
        raw_agg = float(dbg.get("raw_force_aggregate", 0.0) or 0.0)
        filtered = float(dbg.get("smart_force", 0.0) or 0.0)
        def _row(name, value):
            return f"{name:<30} | {value}"

        lines = [
            _row("Scenario", scenario_id),
            _row("Target Force (N)", f"{target_force:.3f}"),
            _row("Controller", controller_type),
            _row("Sampling Rate Hz", f"{ctrl_rate_hz:.3f}"),
            _row("Input Filter Method", active_filter_method),
            _row("Input Alpha", f"{input_alpha:.4f}"),
            _row("Input Beta", f"{input_beta:.4f}"),
            _row("Input Gamma", f"{input_gamma:.4f}"),
            _row("Input Filter Enabled", str(active_filter_enabled)),
            _row("Controller Input (raw|filtered)", f"{raw_agg:.4f} | {filtered:.4f}"),
            "",
            "Controller Parameters",
        ]

        if controller_type.upper() == "PID":
            lines.extend([
                _row("PID Kp", f"{pid_kp:.6f}"),
                _row("PID Ki", f"{pid_ki:.6f}"),
                _row("PID Kd", f"{pid_kd:.6f}"),
            ])
        elif controller_type.upper() == "MPC":
            lines.extend([
                _row("MPC Q", f"{mpc_q:.6g}"),
                _row("MPC R", f"{mpc_r:.6g}"),
                _row("MPC Lf", f"{mpc_lf:.4f}"),
                _row("MPC Ld", f"{mpc_ld:.5f}"),
                _row("MPC Horizon", str(mpc_horizon)),
            ])
        else:
            lines.extend([
                _row("PID Kp", f"{pid_kp:.6f}"),
                _row("PID Ki", f"{pid_ki:.6f}"),
                _row("PID Kd", f"{pid_kd:.6f}"),
                _row("MPC Q", f"{mpc_q:.6g}"),
                _row("MPC R", f"{mpc_r:.6g}"),
                _row("MPC Lf", f"{mpc_lf:.4f}"),
                _row("MPC Ld", f"{mpc_ld:.5f}"),
                _row("MPC Horizon", str(mpc_horizon)),
            ])

        tip_rows = []
        for sensor_name, cfg in sorted(overrides.items(), key=lambda kv: kv[0]):
            if "tip" not in sensor_name.lower():
                continue
            model = str(cfg.get("model", "ideal") or "ideal")
            profile = str(cfg.get("tip_material_profile", cfg.get("material_profile", "-")) or "-")
            young = cfg.get("young", None)
            damping = cfg.get("damping", None)
            poisson = cfg.get("poisson", None)

            y_txt = "-" if young is None else f"{float(young):.4g}"
            d_txt = "-" if damping is None else f"{float(damping):.4g}"
            p_txt = "-" if poisson is None else f"{float(poisson):.4g}"
            tip_rows.append((sensor_name, model, profile, y_txt, d_txt, p_txt))

        if tip_rows:
            lines.append("")
            lines.append(f"Tip Overrides ({len(tip_rows)})")
            max_rows = 8
            for row in tip_rows[:max_rows]:
                sensor_name, model, profile, y_txt, d_txt, p_txt = row
                lines.append(f"- {sensor_name}")
                lines.append(f"  model={model} | profile={profile}")
                lines.append(f"  E={y_txt} | damp={d_txt} | nu={p_txt}")
            if len(tip_rows) > max_rows:
                lines.append(f"... ({len(tip_rows) - max_rows} more)")
        else:
            lines.append("")
            lines.append("Tip Overrides: none")

        return "\n".join(lines)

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

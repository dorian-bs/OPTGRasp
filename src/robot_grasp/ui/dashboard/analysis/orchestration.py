"""Non-DPG orchestration logic for optimization evolution and candidate evaluation.

Role in runtime architecture:
    Contain pure-logic methods for CMA-ES/GA evolution, candidate evaluation,
    scenario management, and optimization parameter handling with no DPG dependency.
Key collaborators:
    - ``robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin``
    - ``robot_grasp.optimization.core``
    - ``robot_grasp.ui.runtime.shared.SharedState``
Invariants and safety constraints:
    - No DearPyGui imports or calls in this module.
    - SharedState access must use lock protection.
    - Force outputs and candidate parameters must stay bounded.
"""

from __future__ import annotations

import json
import logging
import random
import threading
import time
import collections
import heapq
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np

from robot_grasp.optimization.core.evolution import (
    build_optimization_evolution_spec,
    candidate_to_vector,
    clip_candidate,
    clip_range,
    continuous_gene_specs,
    psd_covariance,
    record_optimization_individual_evolution,
    vector_to_candidate,
)
from robot_grasp.optimization.core.fitness import (
    candidate_manufacturing_cost,
    compute_fitness_score,
    controller_compute_stage_ms as _controller_compute_stage_ms_impl,
    resolve_fitness_weights,
)
from robot_grasp.optimization.core.result_export import (
    build_comparison_row,
    build_fitness_component_summary,
    build_scenario_details,
    enrich_candidate_rows,
    fitness_weights_from_config,
    to_jsonable,
)
from robot_grasp.optimization.fitness_grid import (
    FITNESS_GRID_COMPONENTS,
    build_fitness_grid,
    coerce_fitness_grid_sample_count,
    fitness_grid_result_name,
    fitness_grid_status_label,
)
from robot_grasp.optimization.core.engine import (
    ConvergenceDetector,
    cmaes_next_generation_with_family_gene as _cmaes_next_generation_with_family_gene_impl,
    cmaes_next_generation_multi_family as _cmaes_next_generation_multi_family_impl,
    cmaes_next_population_for_family as _cmaes_next_population_for_family_impl,
    evaluation_scenario_sequence as _evaluation_scenario_sequence_impl,
    mutate_candidate as _mutate_candidate_impl,
    optimization_eval_poll_sleep_s as _optimization_eval_poll_sleep_s_impl,
    optimization_segment_wall_timeout_s as _optimization_segment_wall_timeout_s_impl,
    random_candidate as _random_candidate_impl,
    resolve_cma_params,
    split_population_across_families,
)
from robot_grasp.optimization.variables.registry import (
    CONTROLLER_GENE_LABELS,
    CONTROLLER_GENE_ORDER,
    CONTROLLER_INTEGER_GENES,
    CONTROLLER_NUMERIC_GENES,
    controller_default_fixed_values,
    controller_gene_items,
    normalize_controller_fixed_defaults,
)
from robot_grasp.config.scenarios import (
    get_scenario,
    is_position_trajectory_scenario,
    list_scenario_labels,
    scenario_id_to_label,
    scenario_label_to_id,
)
from robot_grasp.config.paths import RUNTIME_PERSISTENCE_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.costs import noise_quality_preset_scales
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.dashboard.helpers.normalization import (
    clamp_float,
    clamp_int,
    normalize_range_pair,
)

logger = logging.getLogger(__name__)


class OptimizationOrchestrationMixin:
    """Provide non-DPG optimization orchestration, evolution, and candidate evaluation logic."""


    @staticmethod
    def _optimization_fixed_defaults_path():
        return RUNTIME_PERSISTENCE_DIR / "optimization_fixed_defaults.json"

    def _controller_gene_items(self):
        return controller_gene_items()

    def _load_optimization_fixed_defaults(self):
        defaults = controller_default_fixed_values()

        path = self._optimization_fixed_defaults_path()
        if not path.exists():
            return defaults

        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return defaults

        return normalize_controller_fixed_defaults(data)

    def _controller_fixed_manual_from_baseline(self, baseline):
        fixed_defaults = controller_default_fixed_values()
        values = {}
        for gene in CONTROLLER_GENE_ORDER:
            raw_value = baseline.get(gene, fixed_defaults[gene])
            if gene == "controller_input_filter_method":
                values[gene] = str(ui_defaults.canonical_input_filter_method(raw_value))
            elif gene in CONTROLLER_INTEGER_GENES:
                values[gene] = int(raw_value)
            elif gene in CONTROLLER_NUMERIC_GENES:
                values[gene] = float(raw_value)
            else:
                values[gene] = str(raw_value)
        return values

    def _optimization_preferences_payload(self):
        return {
            "optimization_sensor_groups_text": str(getattr(self, "optimization_sensor_groups_text", "") or ""),
            "optimization_link_selected_tips": bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))),
            "optimization_sensor_families_text": str(getattr(self, "optimization_sensor_families_text", "") or ""),
            "optimization_sensor_family_evolution_mode": self._selected_sensor_family_evolution_mode(
                getattr(self, "optimization_sensor_family_evolution_mode", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE", "separate_population"))
            ),
            "optimization_scenarios_text": str(getattr(self, "optimization_scenarios_text", "") or ""),
            "optimization_pop_size": int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            "optimization_parallel_workers": int(getattr(self, "optimization_parallel_workers", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1))),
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
            "optimization_material_range_scope": self._selected_material_range_scope(
                getattr(self, "optimization_material_range_scope", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_RANGE_SCOPE", "general"))
            ),
            "optimization_material_family_ranges_json": self._normalized_optimization_material_family_ranges_json(),
            "optimization_material_backend_body_type": str(self._selected_optimization_material_body_type()),
            "optimization_material_presets_text": str(getattr(self, "optimization_material_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch")) or ""),
            "optimization_material_preset_scope": self._selected_material_preset_scope(
                getattr(self, "optimization_material_preset_scope", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESET_SCOPE", "general"))
            ),
            "optimization_material_family_presets_json": self._normalized_optimization_material_family_presets_json(),
            "optimization_noise_quality_presets_text": str(getattr(self, "optimization_noise_quality_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT", "low, medium, high")) or ""),
            "optimization_object_material_presets_text": str(getattr(self, "optimization_object_material_presets_text", ", ".join([str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))])) or ""),
            "optimization_material_fixed_family": str(getattr(self, "optimization_material_fixed_family", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE) or sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE),
            "optimization_material_fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_material_fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_material_fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
            "optimization_coevolve_controller": bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)),
            "optimization_controller_genes_text": str(getattr(self, "optimization_controller_genes_text", "") or ""),
            "optimization_use_current_values_for_fixed": bool(getattr(self, "optimization_use_current_values_for_fixed", True)),
            "optimization_controller_types_text": str(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)),
            "optimization_input_filter_methods_text": str(getattr(self, "optimization_input_filter_methods_text", ", ".join([str(ui_defaults.canonical_input_filter_method(v)) for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf")))])) or ""),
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
            "optimization_pre_contact_velocity_scale_min": float(getattr(self, "optimization_pre_contact_velocity_scale_min", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN)),
            "optimization_pre_contact_velocity_scale_max": float(getattr(self, "optimization_pre_contact_velocity_scale_max", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX)),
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
            "optimization_algorithm": str(getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")) or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")),
            "optimization_cma_step_scale": float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
            "optimization_cma_mean_lr": float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
            "optimization_cma_cov_lr": float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
            "optimization_cma_elite_frac": float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
            "optimization_cma_cov_reg": float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
            "optimization_cma_category_mutation_prob": float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
            "optimization_fitness_tracking_weight": float(getattr(self, "optimization_fitness_tracking_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
            "optimization_fitness_overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            "optimization_fitness_smoothness_weight": float(getattr(self, "optimization_fitness_smoothness_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
            "optimization_fitness_effort_weight": float(getattr(self, "optimization_fitness_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
            "optimization_fitness_cost_weight": float(getattr(self, "optimization_fitness_cost_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
            "optimization_fitness_grid_enabled": bool(getattr(self, "optimization_fitness_grid_enabled", False)),
            "optimization_fitness_tracking_min": float(getattr(self, "optimization_fitness_tracking_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
            "optimization_fitness_tracking_max": float(getattr(self, "optimization_fitness_tracking_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
            "optimization_fitness_tracking_samples": coerce_fitness_grid_sample_count(getattr(self, "optimization_fitness_tracking_samples", 1)),
            "optimization_fitness_overshoot_min": float(getattr(self, "optimization_fitness_overshoot_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            "optimization_fitness_overshoot_max": float(getattr(self, "optimization_fitness_overshoot_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            "optimization_fitness_overshoot_samples": coerce_fitness_grid_sample_count(getattr(self, "optimization_fitness_overshoot_samples", 1)),
            "optimization_fitness_smoothness_min": float(getattr(self, "optimization_fitness_smoothness_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
            "optimization_fitness_smoothness_max": float(getattr(self, "optimization_fitness_smoothness_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
            "optimization_fitness_smoothness_samples": coerce_fitness_grid_sample_count(getattr(self, "optimization_fitness_smoothness_samples", 1)),
            "optimization_fitness_effort_min": float(getattr(self, "optimization_fitness_effort_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
            "optimization_fitness_effort_max": float(getattr(self, "optimization_fitness_effort_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
            "optimization_fitness_effort_samples": coerce_fitness_grid_sample_count(getattr(self, "optimization_fitness_effort_samples", 1)),
            "optimization_fitness_cost_min": float(getattr(self, "optimization_fitness_cost_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
            "optimization_fitness_cost_max": float(getattr(self, "optimization_fitness_cost_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
            "optimization_fitness_cost_samples": coerce_fitness_grid_sample_count(getattr(self, "optimization_fitness_cost_samples", 1)),
            "optimization_fitness_warmup_skip_s": float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
            "optimization_seed": int(getattr(self, "optimization_seed", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_SEED", 0))),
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
            f"Algorithm: {str(params.get('optimization_algorithm', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_ALGORITHM', 'ga')))}",
            f"Sensor Family Evolution: {str(params.get('optimization_sensor_family_evolution_mode', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE', 'separate_population')))}",
            f"Population / Generations: {int(params.get('optimization_pop_size', ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))} / {int(params.get('optimization_generations', ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS))}",
            (
                "Parallel Workers (hidden): "
                f"{int(params.get('optimization_parallel_workers', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_PARALLEL_WORKERS', 1)))}"
            ),
            "Eval Duration (sim s): auto (derived from selected scenario end-times)",
            f"Speed Scale: x{float(params.get('optimization_runtime_speed_scale', ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)):.2f}",
            f"Fitness Measurement: {'noisy' if bool(params.get('optimization_use_noisy_measurement', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT', True))) else 'ideal'}",
            f"Fitness Grid Search: {bool(params.get('optimization_fitness_grid_enabled', False))}",
            (
                "Fitness Weights (tracking, overshoot, smoothness, effort, cost): "
                f"({float(params.get('optimization_fitness_tracking_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT', 1.0))):.3f}, "
                f"{float(params.get('optimization_fitness_overshoot_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT', 0.60))):.3f}, "
                f"{float(params.get('optimization_fitness_smoothness_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT', 0.25))):.3f}, "
                f"{float(params.get('optimization_fitness_effort_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT', 0.05))):.3f}, "
                f"{float(params.get('optimization_fitness_cost_weight', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT', 0.0))):.3f})"
            ),
            f"Warmup Skip (s): {float(params.get('optimization_fitness_warmup_skip_s', getattr(ui_defaults, 'DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S', 0.05))):.3f}",
            f"Selected Tips: {selected_tips if str(selected_tips).strip() else 'auto (all tips)'}",
            f"Sensor Families: {sensor_families if str(sensor_families).strip() else 'default'}",
            f"Scenarios: {scenarios if str(scenarios).strip() else 'active scenario'}",
            f"Material Coevolution: {bool(params.get('optimization_coevolve_material', True))}",
            f"Material Body Backend: {str(params.get('optimization_material_backend_body_type', sensor_defaults.DEFAULT_TIP_BODY_TYPE))}",
            f"Material Range Scope: {str(params.get('optimization_material_range_scope', 'general'))}",
            f"Controller Coevolution: {bool(params.get('optimization_coevolve_controller', True))}",
        ]
        return "\n".join(lines)

    def _capture_optimization_current_run_params(self, *, headless):
        params = self._optimization_preferences_payload()
        params["headless"] = bool(headless)
        with self.state.lock:
            params["xml_file"] = str(getattr(self.state, "xml_file", ui_defaults.DEFAULT_XML_FILE) or ui_defaults.DEFAULT_XML_FILE)
            params["controller_type"] = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            params["target_force"] = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
        self.optimization_current_run_params = params
        self._sync_optimization_current_run_params_ui()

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
            for deque_buf in getattr(self.state, "tactile_data_noisy", {}).values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "tactile_force_data", {}).values():
                deque_buf.clear()
            runtime_queue = getattr(self.state, "runtime_sample_queue", None)
            if runtime_queue is not None:
                runtime_queue.clear()
                self.state.runtime_sample_seq = 0
                self.state.runtime_sample_drop_count = 0
            tf_queue = getattr(self.state, "target_force_full_queue", None)
            if tf_queue is not None:
                tf_queue.clear()
            tf_time_buf = getattr(self.state, "plot_data_target_force_full_time", None)
            if tf_time_buf is not None:
                tf_time_buf.clear()
            tf_val_buf = getattr(self.state, "plot_data_target_force_full_value", None)
            if tf_val_buf is not None:
                tf_val_buf.clear()
            self.state.debug_info = {}
            self.state.optimization_preview_done = False
            self.state.mode = "run"
            self.state.preserve_camera_on_reset = True
            self.state.reset_flag = True
        reset_event = getattr(self.state, "optimization_runtime_reset_event", None)
        if isinstance(reset_event, threading.Event):
            reset_event.clear()
        debug_event = getattr(self.state, "optimization_debug_update_event", None)
        if isinstance(debug_event, threading.Event):
            debug_event.clear()

    def _optimization_range_pair_specs(self):
        return {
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

    def _set_optimization_bool_param(self, field, app_data, sync_ui):
        bool_fields = {
            "optimization_link_selected_tips",
            "optimization_coevolve_material",
            "optimization_coevolve_controller",
            "optimization_use_current_values_for_fixed",
            "optimization_run_headless",
            "optimization_evolution_use_moving_average",
            "optimization_sensor_model_strict_mode",
            "optimization_use_noisy_measurement",
            "optimization_fitness_grid_enabled",
        }
        if field not in bool_fields:
            return False

        setattr(self, field, bool(app_data))

        if field in {"optimization_coevolve_material", "optimization_coevolve_controller"} and sync_ui:
            self._sync_optimization_section_visibility()
        if field == "optimization_fitness_grid_enabled" and sync_ui:
            self._sync_optimization_section_visibility()
        if field == "optimization_evolution_use_moving_average" and sync_ui:
            self._sync_optimization_evolution_plot_series()

        self._save_optimization_preferences()
        return True

    @staticmethod
    def _optimization_parallel_worker_factors(pop_size):
        """Return all valid worker counts for a given population size."""
        pop = max(1, int(pop_size))
        return [candidate for candidate in range(1, pop + 1) if int(pop % candidate) == 0]

    def _normalize_optimization_parallel_workers(self, raw_value, pop_size):
        pop = max(1, int(pop_size))
        valid_values = self._optimization_parallel_worker_factors(pop)
        if not valid_values:
            return 1

        worker_min = int(getattr(ui_defaults, "OPTIMIZATION_PARALLEL_WORKERS_MIN", 1))
        valid_values = [int(v) for v in valid_values if int(v) >= int(worker_min)]
        if not valid_values:
            valid_values = [1]

        fallback = int(
            getattr(
                self,
                "optimization_parallel_workers",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1),
            )
        )
        requested = int(clamp_int(
            raw_value,
            int(worker_min),
            pop,
            fallback,
        ))
        if int(requested) in valid_values:
            return int(requested)

        lower_or_equal = [int(v) for v in valid_values if int(v) <= int(requested)]
        if lower_or_equal:
            return int(lower_or_equal[-1])
        return int(valid_values[0])

    def _optimization_float_bounds(self):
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
            "optimization_pid_kp_min": (getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6)),
            "optimization_pid_kp_max": (getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6)),
            "optimization_pid_ki_min": (getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6)),
            "optimization_pid_ki_max": (getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6)),
            "optimization_pid_kd_min": (getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6)),
            "optimization_pid_kd_max": (getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6)),
            "optimization_mpc_q_min": (getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8), getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9)),
            "optimization_mpc_q_max": (getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8), getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9)),
            "optimization_mpc_r_min": (getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8), getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9)),
            "optimization_mpc_r_max": (getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8), getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9)),
            "optimization_mpc_lf_min": (getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4)),
            "optimization_mpc_lf_max": (getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4)),
            "optimization_mpc_ld_min": (getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3)),
            "optimization_mpc_ld_max": (getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3)),
            "optimization_ctrl_rate_min_hz": (getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1), getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0)),
            "optimization_ctrl_rate_max_hz": (getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1), getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0)),
            "optimization_pre_contact_velocity_scale_min": (getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MIN", 0.01), getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX", 3.0)),
            "optimization_pre_contact_velocity_scale_max": (getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MIN", 0.01), getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX", 3.0)),
            "optimization_input_alpha_min": (getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0)),
            "optimization_input_alpha_max": (getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0)),
            "optimization_input_beta_min": (getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0)),
            "optimization_input_beta_max": (getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0)),
            "optimization_input_gamma_min": (getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0)),
            "optimization_input_gamma_max": (getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0)),
            "optimization_runtime_speed_scale": (ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN, ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX),
            "optimization_cma_step_scale": (getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MIN", 0.05), getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MAX", 3.0)),
            "optimization_cma_mean_lr": (getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MIN", 0.05), getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MAX", 1.0)),
            "optimization_cma_cov_lr": (getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MIN", 0.01), getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MAX", 1.0)),
            "optimization_cma_elite_frac": (getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MIN", 0.05), getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MAX", 0.9)),
            "optimization_cma_cov_reg": (getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MIN", 1e-8), getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MAX", 1e-2)),
            "optimization_cma_category_mutation_prob": (getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX", 1.0)),
            "optimization_fitness_tracking_weight": (getattr(ui_defaults, "OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MAX", 10.0)),
            "optimization_fitness_overshoot_weight": (getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX", 10.0)),
            "optimization_fitness_smoothness_weight": (getattr(ui_defaults, "OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MAX", 10.0)),
            "optimization_fitness_effort_weight": (getattr(ui_defaults, "OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MAX", 5.0)),
            "optimization_fitness_cost_weight": (getattr(ui_defaults, "OPTIMIZATION_FITNESS_COST_WEIGHT_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_FITNESS_COST_WEIGHT_MAX", 10.0)),
            "optimization_fitness_warmup_skip_s": (getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MIN", 0.0), getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MAX", 5.0)),
        }
        for component in FITNESS_GRID_COMPONENTS:
            bounds[component.min_field] = (float(component.hard_min), float(component.hard_max))
            bounds[component.max_field] = (float(component.hard_min), float(component.hard_max))
        return bounds

    def _fitness_grid_sample_count_fields(self) -> set[str]:
        """Return optimization preference names that hold grid sample counts."""

        return {component.sample_count_field for component in FITNESS_GRID_COMPONENTS}

    def _set_optimization_param(self, sender, app_data, user_data):
        field = str(user_data or "").strip()
        if not field:
            return
        sync_ui = sender is not None
        if self._set_optimization_range_pair_param(field, app_data, sync_ui):
            return
        if self._set_optimization_text_param(field, app_data, sync_ui):
            return
        if self._set_optimization_bool_param(field, app_data, sync_ui):
            return
        if self._set_optimization_int_param(field, app_data, sync_ui):
            return
        self._set_optimization_float_param(field, app_data, sync_ui)

    @staticmethod
    def _split_csv_tokens(raw_text):
        text = str(raw_text or "")
        return [tok.strip() for tok in text.split(",") if tok.strip()]

    @staticmethod
    def _normalize_tip_text_tokens(raw_text):
        text = str(raw_text or "").replace(";", ",").replace("+", ",")
        return [tok.strip() for tok in text.split(",") if tok.strip()]

    def _parse_sensor_groups(self, raw_text):
        _ = raw_text
        # Tip-level independent coevolution is intentionally disabled in the UI.
        # Always evolve all available tip sensors as a single linked group.
        selected_tips = self._parse_selected_tip_sensors("")
        if not selected_tips:
            return []
        return [selected_tips]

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
        filtered = [sid for sid in normalized if not is_position_trajectory_scenario(sid)]
        return sorted(set(filtered))

    def _selected_optimization_material_body_type(self):
        raw = getattr(self, "optimization_material_backend_body_type", sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        return self._normalize_tip_body_type(raw)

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
            selected = set(self._selected_sensor_families_no_default(getattr(self, "optimization_sensor_families_text", "")))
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
            self._after_optimization_selector_checkbox(kind)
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

        if kind == "material_family_preset":
            payload = dict(user_data or {}) if isinstance(user_data, dict) else {}
            family_key = self._material_range_family_key(payload.get("family", ""))
            preset_name = sensor_defaults.canonical_tip_material_profile(payload.get("value", value))
            self._set_optimization_material_family_preset_value(family_key, preset_name, checked)
            self._save_optimization_preferences()
            self._after_optimization_selector_checkbox(kind)
            return

        if kind == "noise_preset":
            selected = set(
                self._selected_noise_presets(
                    getattr(
                        self,
                        "optimization_noise_quality_presets_text",
                        ui_defaults.DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT,
                    )
                )
            )
            preset_name = ui_defaults.canonical_noise_quality_preset(value)
            if checked:
                selected.add(preset_name)
            else:
                selected.discard(preset_name)
            preferred_order = [str(v) for v in list(ui_defaults.NOISE_QUALITY_PRESET_OPTIONS)]
            ordered = [name for name in preferred_order if name in selected]
            self.optimization_noise_quality_presets_text = ", ".join(ordered)
            self._sync_optimization_evolution_plot_series()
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

    def _after_optimization_selector_checkbox(self, kind):
        """Handle UI-specific selector side effects in dashboard subclasses."""
        _ = kind

    def _set_optimization_controller_gene_checkbox(self, sender, app_data, user_data):
        gene = str(user_data or "").strip()
        if not gene:
            return
        selected = set(self._selected_gene_set(getattr(self, "optimization_controller_genes_text", "")))
        if bool(app_data):
            selected.add(gene)
        else:
            selected.discard(gene)

        ordered = [g for g in CONTROLLER_GENE_ORDER if g in selected]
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
        filtered = [sid for sid in normalized if not is_position_trajectory_scenario(sid)]
        return sorted(set(filtered))

    def _selected_sensor_families_no_default(self, raw_text):
        tokens = self._split_csv_tokens(raw_text)
        families = []
        for token in tokens:
            fam = str(token).strip().upper()
            if fam == "IDEAL":
                families.append("ideal")
            elif fam:
                families.append(fam)
        return sorted(set(families))

    def _selected_sensor_families(self, raw_text):
        selected = self._selected_sensor_families_no_default(raw_text)
        if selected:
            return selected

        # Avoid reintroducing ideal unexpectedly when the UI family text is empty.
        available = []
        try:
            available = [
                ("ideal" if str(name).strip().lower() == "ideal" else str(name).strip().upper())
                for name in list(self._sensor_family_items() or [])
                if str(name).strip()
            ]
        except (TypeError, ValueError, AttributeError):
            log_event(logger, logging.DEBUG, "sensor_family_list_failed", "Failed to enumerate sensor families")
            available = []

        available = [name for name in available if name]
        non_ideal = [name for name in available if name != "ideal"]
        if non_ideal:
            return sorted(set(non_ideal))
        if available:
            return sorted(set(available))
        return ["ideal"]

    @staticmethod
    def _selected_material_presets(raw_text):
        tokens = OptimizationOrchestrationMixin._split_csv_tokens(raw_text)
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
    def _selected_noise_presets(raw_text):
        tokens = OptimizationOrchestrationMixin._split_csv_tokens(raw_text)
        allowed = set(ui_defaults.NOISE_QUALITY_PRESET_OPTIONS)
        selected = []
        for token in tokens:
            preset = ui_defaults.canonical_noise_quality_preset(token)
            if preset in allowed and str(token).strip():
                selected.append(preset)
        preferred_order = [str(v) for v in list(ui_defaults.NOISE_QUALITY_PRESET_OPTIONS)]
        return [name for name in preferred_order if name in set(selected)]

    @staticmethod
    def _selected_object_material_presets(raw_text):
        tokens = OptimizationOrchestrationMixin._split_csv_tokens(raw_text)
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
        tokens = [str(tok).strip().upper() for tok in OptimizationOrchestrationMixin._split_csv_tokens(raw_text)]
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
            for tok in OptimizationOrchestrationMixin._split_csv_tokens(raw_text)
        ]
        preferred_order = [
            str(ui_defaults.canonical_input_filter_method(v))
            for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf")))
        ]
        allowed = set(preferred_order)
        chosen = [tok for tok in tokens if tok in allowed]
        if not chosen:
            return list(preferred_order)
        return [method for method in preferred_order if method in set(chosen)]

    @staticmethod
    def _selected_control_modes(raw_text):
        tokens = [str(tok).strip().title() for tok in OptimizationOrchestrationMixin._split_csv_tokens(raw_text)]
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
        return {str(tok).strip() for tok in OptimizationOrchestrationMixin._split_csv_tokens(raw_text) if str(tok).strip()}

    @staticmethod
    def _selected_material_mode(raw_text):
        mode = str(raw_text or "continuous").strip().lower()
        return "preset_subset" if mode == "preset_subset" else "continuous"

    @staticmethod
    def _selected_material_range_scope(raw_text):
        """Return canonical material range scope token."""
        scope = str(raw_text or "general").strip().lower().replace("-", "_")
        return "specific" if scope in {"specific", "family", "per_family", "family_specific"} else "general"

    @staticmethod
    def _selected_material_preset_scope(raw_text):
        """Return canonical material preset scope token."""
        scope = str(raw_text or "general").strip().lower().replace("-", "_")
        return "specific" if scope in {"specific", "family", "per_family", "family_specific"} else "general"

    @staticmethod
    def _material_range_family_key(family_name):
        """Return canonical key used in per-family material range payloads."""
        token = str(family_name or "").strip()
        if token.lower() == "ideal":
            return "ideal"
        return token.upper()

    @staticmethod
    def _material_range_hard_bounds():
        """Return hard optimization bounds by material range name."""
        return {
            "young": (float(ui_defaults.OPT_YOUNG_MIN), float(ui_defaults.OPT_YOUNG_MAX)),
            "damping": (float(ui_defaults.OPT_DAMPING_MIN), float(ui_defaults.OPT_DAMPING_MAX)),
            "poisson": (float(ui_defaults.OPT_POISSON_MIN), float(ui_defaults.OPT_POISSON_MAX)),
        }

    def _optimization_shared_material_ranges_payload(self):
        """Return clipped shared material ranges as JSON-serializable pairs."""
        return {
            "young": list(self._clip_range(
                getattr(self, "optimization_young_min", ui_defaults.OPT_YOUNG_MIN),
                getattr(self, "optimization_young_max", ui_defaults.OPT_YOUNG_MAX),
                ui_defaults.OPT_YOUNG_MIN,
                ui_defaults.OPT_YOUNG_MAX,
            )),
            "damping": list(self._clip_range(
                getattr(self, "optimization_damping_min", ui_defaults.OPT_DAMPING_MIN),
                getattr(self, "optimization_damping_max", ui_defaults.OPT_DAMPING_MAX),
                ui_defaults.OPT_DAMPING_MIN,
                ui_defaults.OPT_DAMPING_MAX,
            )),
            "poisson": list(self._clip_range(
                getattr(self, "optimization_poisson_min", ui_defaults.OPT_POISSON_MIN),
                getattr(self, "optimization_poisson_max", ui_defaults.OPT_POISSON_MAX),
                ui_defaults.OPT_POISSON_MIN,
                ui_defaults.OPT_POISSON_MAX,
            )),
        }

    @staticmethod
    def _normalize_material_range_pair(raw_pair, fallback_pair, hard_pair):
        """Normalize one material min/max pair against hard bounds."""
        fallback_lower = float(fallback_pair[0])
        fallback_upper = float(fallback_pair[1])
        raw_lower = fallback_lower
        raw_upper = fallback_upper
        if isinstance(raw_pair, dict):
            raw_lower = raw_pair.get("min", raw_pair.get("lo", raw_pair.get("lower", fallback_lower)))
            raw_upper = raw_pair.get("max", raw_pair.get("hi", raw_pair.get("upper", fallback_upper)))
        elif isinstance(raw_pair, (list, tuple)) and len(raw_pair) >= 2:
            raw_lower = raw_pair[0]
            raw_upper = raw_pair[1]
        lower_value, upper_value = normalize_range_pair(
            [raw_lower, raw_upper],
            hard_lo=float(hard_pair[0]),
            hard_hi=float(hard_pair[1]),
            fallback_lo=fallback_lower,
            fallback_hi=fallback_upper,
            as_int=False,
        )
        return [float(lower_value), float(upper_value)]

    def _decoded_optimization_material_family_ranges(self):
        """Decode and clamp the persisted per-family material range JSON."""
        raw_ranges = getattr(self, "optimization_material_family_ranges_json", "{}")
        source = {}
        if isinstance(raw_ranges, dict):
            source = dict(raw_ranges)
        elif str(raw_ranges or "").strip():
            try:
                loaded = json.loads(str(raw_ranges))
            except (json.JSONDecodeError, TypeError, ValueError):
                loaded = {}
            if isinstance(loaded, dict):
                source = loaded

        shared_ranges = self._optimization_shared_material_ranges_payload()
        hard_bounds = self._material_range_hard_bounds()
        normalized = {}
        for raw_family, raw_payload in source.items():
            family_key = self._material_range_family_key(raw_family)
            if not family_key or not isinstance(raw_payload, dict):
                continue
            family_ranges = {}
            for range_name in ("young", "damping", "poisson"):
                raw_pair = raw_payload.get(range_name)
                if raw_pair is None:
                    raw_pair = [
                        raw_payload.get(f"{range_name}_min", shared_ranges[range_name][0]),
                        raw_payload.get(f"{range_name}_max", shared_ranges[range_name][1]),
                    ]
                family_ranges[range_name] = self._normalize_material_range_pair(
                    raw_pair,
                    shared_ranges[range_name],
                    hard_bounds[range_name],
                )
            normalized[family_key] = family_ranges
        return normalized

    def _optimization_material_family_ranges_for_selection(self, selected_families=None):
        """Return per-family material ranges, filling selected families from shared bounds."""
        ranges_by_family = self._decoded_optimization_material_family_ranges()
        shared_ranges = self._optimization_shared_material_ranges_payload()
        if selected_families is None:
            selected_families = self._selected_sensor_families(
                getattr(self, "optimization_sensor_families_text", "")
            )
        for family_name in list(selected_families or []):
            family_key = self._material_range_family_key(family_name)
            if not family_key or family_key in ranges_by_family:
                continue
            ranges_by_family[family_key] = {
                range_name: list(shared_ranges[range_name])
                for range_name in ("young", "damping", "poisson")
            }
        return ranges_by_family

    def _normalized_optimization_material_family_ranges_json(self):
        """Return canonical JSON for persisted per-family material ranges."""
        ranges_by_family = self._decoded_optimization_material_family_ranges()
        if self._selected_material_range_scope(
            getattr(self, "optimization_material_range_scope", "general")
        ) == "specific":
            ranges_by_family = self._optimization_material_family_ranges_for_selection()
        try:
            return json.dumps(ranges_by_family, sort_keys=True)
        except (TypeError, ValueError):
            return "{}"

    def _optimization_shared_material_presets_payload(self):
        """Return globally selected material presets in canonical UI order."""
        selected = set(self._selected_material_presets(getattr(self, "optimization_material_presets_text", "")))
        preferred_order = [
            str(profile_name)
            for profile_name in list(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))
        ]
        ordered = [name for name in preferred_order if name in selected]
        if ordered:
            return ordered
        fallback = sensor_defaults.default_tip_material_profile_for_family("ideal")
        return [str(fallback)] if fallback in preferred_order else list(preferred_order[:1])

    def _normalize_material_preset_payload(self, raw_payload):
        """Normalize a JSON-compatible material preset payload to profile names."""
        if isinstance(raw_payload, dict):
            raw_payload = raw_payload.get("presets", [])
        if isinstance(raw_payload, str):
            raw_values = self._split_csv_tokens(raw_payload)
        elif isinstance(raw_payload, (list, tuple, set)):
            raw_values = list(raw_payload)
        else:
            raw_values = []

        allowed = set(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))
        preferred_order = [
            str(profile_name)
            for profile_name in list(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))
        ]
        selected = []
        for value in raw_values:
            profile = sensor_defaults.canonical_tip_material_profile(value)
            if profile in allowed:
                selected.append(profile)
        if not selected:
            selected = self._optimization_shared_material_presets_payload()
        return [name for name in preferred_order if name in set(selected)]

    def _decoded_optimization_material_family_presets(self):
        """Decode and normalize persisted per-family material preset JSON."""
        raw_presets = getattr(self, "optimization_material_family_presets_json", "{}")
        source = {}
        if isinstance(raw_presets, dict):
            source = dict(raw_presets)
        elif str(raw_presets or "").strip():
            try:
                loaded = json.loads(str(raw_presets))
            except (json.JSONDecodeError, TypeError, ValueError):
                loaded = {}
            if isinstance(loaded, dict):
                source = loaded

        normalized = {}
        for raw_family, raw_payload in source.items():
            family_key = self._material_range_family_key(raw_family)
            if not family_key:
                continue
            normalized[family_key] = self._normalize_material_preset_payload(raw_payload)
        return normalized

    def _optimization_material_family_presets_for_selection(self, selected_families=None):
        """Return per-family material presets, filling selected families from global presets."""
        presets_by_family = self._decoded_optimization_material_family_presets()
        shared_presets = self._optimization_shared_material_presets_payload()
        if selected_families is None:
            selected_families = self._selected_sensor_families(
                getattr(self, "optimization_sensor_families_text", "")
            )
        for family_name in list(selected_families or []):
            family_key = self._material_range_family_key(family_name)
            if not family_key or family_key in presets_by_family:
                continue
            presets_by_family[family_key] = list(shared_presets)
        return presets_by_family

    def _normalized_optimization_material_family_presets_json(self):
        """Return canonical JSON for persisted per-family material preset selections."""
        presets_by_family = self._decoded_optimization_material_family_presets()
        if self._selected_material_preset_scope(
            getattr(self, "optimization_material_preset_scope", "general")
        ) == "specific":
            presets_by_family = self._optimization_material_family_presets_for_selection()
        try:
            return json.dumps(presets_by_family, sort_keys=True)
        except (TypeError, ValueError):
            return "{}"

    def _set_optimization_material_family_preset_value(self, family_name, preset_name, checked):
        """Update one per-family material preset selection and persist canonical JSON."""
        family_key = self._material_range_family_key(family_name)
        if not family_key:
            return []
        profile = sensor_defaults.canonical_tip_material_profile(preset_name)
        allowed = set(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))
        if profile not in allowed:
            return []

        presets_by_family = self._optimization_material_family_presets_for_selection()
        selected = set(presets_by_family.get(family_key, self._optimization_shared_material_presets_payload()))
        if checked:
            selected.add(profile)
        else:
            selected.discard(profile)
        preferred_order = [
            str(profile_name)
            for profile_name in list(self._tip_profile_items_for_body(self._selected_optimization_material_body_type()))
        ]
        ordered = [name for name in preferred_order if name in selected]
        if not ordered:
            ordered = [profile]
        presets_by_family[family_key] = ordered
        self.optimization_material_family_presets_json = json.dumps(presets_by_family, sort_keys=True)
        return ordered

    def _set_optimization_material_family_range_value(self, family_name, field_name, raw_value):
        """Update one per-family material range endpoint and persist canonical JSON."""
        field_token = str(field_name or "").strip().lower()
        if "_" not in field_token:
            return []
        range_name, endpoint = field_token.rsplit("_", 1)
        if range_name not in {"young", "damping", "poisson"} or endpoint not in {"min", "max"}:
            return []

        family_key = self._material_range_family_key(family_name)
        if not family_key:
            return []

        ranges_by_family = self._optimization_material_family_ranges_for_selection()
        shared_ranges = self._optimization_shared_material_ranges_payload()
        hard_bounds = self._material_range_hard_bounds()
        family_ranges = ranges_by_family.setdefault(
            family_key,
            {range_item: list(shared_ranges[range_item]) for range_item in ("young", "damping", "poisson")},
        )
        current_pair = list(family_ranges.get(range_name, shared_ranges[range_name]))
        endpoint_index = 0 if endpoint == "min" else 1
        bounded_value = clamp_float(
            raw_value,
            float(hard_bounds[range_name][0]),
            float(hard_bounds[range_name][1]),
            float(current_pair[endpoint_index]),
        )
        current_pair[endpoint_index] = float(bounded_value)
        lower_value, upper_value = normalize_range_pair(
            current_pair,
            hard_lo=float(hard_bounds[range_name][0]),
            hard_hi=float(hard_bounds[range_name][1]),
            fallback_lo=float(shared_ranges[range_name][0]),
            fallback_hi=float(shared_ranges[range_name][1]),
            as_int=False,
        )
        normalized_pair = [float(lower_value), float(upper_value)]
        family_ranges[range_name] = normalized_pair
        ranges_by_family[family_key] = family_ranges
        self.optimization_material_family_ranges_json = json.dumps(ranges_by_family, sort_keys=True)
        return normalized_pair

    @staticmethod
    def _selected_optimization_algorithm(raw_text):
        from robot_grasp.optimization.core import defaults as opt_defaults
        return opt_defaults.canonical_optimization_algorithm(raw_text)

    @staticmethod
    def _selected_sensor_family_evolution_mode(raw_text: object) -> str:
        """Return canonical sensor-family evolution mode from UI/config text."""

        from robot_grasp.optimization.core import defaults as opt_defaults
        return opt_defaults.canonical_sensor_family_evolution_mode(raw_text)

    def _sensor_family_evolution_mode(self) -> str:
        """Return the active sensor-family evolution mode."""

        return self._selected_sensor_family_evolution_mode(
            getattr(
                self,
                "optimization_sensor_family_evolution_mode",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE", "separate_population"),
            )
        )

    def _optimization_evolves_sensor_family(self) -> bool:
        """Return whether sensor family is encoded as a categorical genome field."""

        return self._sensor_family_evolution_mode() == getattr(
            ui_defaults,
            "OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_GENE",
            "genome",
        )

    def _optimization_population_family_divisor(self) -> int:
        """Return family divisor required for the current population mode."""

        if self._optimization_evolves_sensor_family():
            return 1
        families = self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        return max(1, len(list(families)))

    @staticmethod
    def _clip_range(lo, hi, hard_lo, hard_hi):
        return clip_range(lo, hi, hard_lo, hard_hi)

    def _optimization_evolution_spec(
        self,
        *,
        sensor_groups,
        families,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
        noise_quality_cfg=None,
        evolve_family: bool = False,
    ):
        return build_optimization_evolution_spec(
            sensor_groups=sensor_groups,
            families=families,
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            noise_quality_cfg=noise_quality_cfg,
            evolve_family=evolve_family,
        )

    def _build_optimization_noise_quality_cfg(self):
        presets = self._selected_noise_presets(
            getattr(
                self,
                "optimization_noise_quality_presets_text",
                ui_defaults.DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT,
            )
        )
        if not presets:
            return {
                "coevolve": False,
                "presets": [str(ui_defaults.DEFAULT_NOISE_QUALITY_PRESET)],
                "fixed": str(ui_defaults.DEFAULT_NOISE_QUALITY_PRESET),
            }
        return {
            "coevolve": len(presets) > 1,
            "presets": list(presets),
            "fixed": str(presets[0]),
        }

    def _record_optimization_individual_evolution(self, candidate, spec, evaluated_count, pop_size=1):
        return record_optimization_individual_evolution(
            self.state,
            candidate,
            spec,
            evaluated_count,
            pop_size,
        )

    @staticmethod
    def _clip_candidate(candidate):
        return clip_candidate(candidate)

    def _build_candidate_label(self, rank, scored_item):
        candidate = dict(scored_item.get("candidate", {}) or {})
        fitness = float(scored_item.get("fitness", float("-inf")))
        family = str(candidate.get("family", "ideal"))
        scenario_id = str(candidate.get("scenario_id", ""))
        controller_type = str(candidate.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE))
        group_sz = len(list(candidate.get("sensor_group", []) or []))
        return f"#{rank} fit={fitness:.4f} | {family} | {controller_type} | {scenario_id} | sensors={group_sz}"

    def _on_select_saved_optimization_result(self, sender, app_data, user_data):
        self.optimization_selected_saved_result = str(app_data or "").strip()

    def _on_select_best_candidate(self, sender, app_data, user_data):
        self.optimization_selected_best_candidate = str(app_data or "").strip()

    @staticmethod
    def _select_best_candidate_for_runtime_apply(
        ranked_candidates,
        global_best_row,
        global_scored_heap,
    ):
        """Select the highest-fitness candidate for end-of-run runtime apply.

        Candidate rows may come from multiple tracking paths while optimization is
        running. Pick the highest-fitness row across all available sources to
        guarantee that manual mode receives the true run champion.
        """

        def _finite_fitness(raw_value):
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                return float("-inf")
            if not np.isfinite(value):
                return float("-inf")
            return float(value)

        def _normalize_row(row, *, source, fitness_override=None):
            row_map = dict(row or {})
            candidate = dict(row_map.get("candidate", {}) or {})
            if not candidate:
                return None
            fitness = _finite_fitness(
                row_map.get("fitness", float("-inf"))
                if fitness_override is None
                else fitness_override
            )
            return {
                "source": str(source),
                "candidate": candidate,
                "fitness": float(fitness),
                "generation": int(row_map.get("generation", 0) or 0),
            }

        candidates = []

        ranked = list(ranked_candidates or [])
        if ranked:
            normalized = _normalize_row(ranked[0], source="ranked")
            if normalized is not None:
                candidates.append(normalized)

        normalized_global = _normalize_row(global_best_row, source="global_snapshot")
        if normalized_global is not None:
            candidates.append(normalized_global)

        heap_rows = list(global_scored_heap or [])
        if heap_rows:
            heap_best = max(
                heap_rows,
                key=lambda item: _finite_fitness(item[0]),
            )
            heap_best_row = heap_best[2] if len(heap_best) >= 3 else {}
            normalized_heap = _normalize_row(
                heap_best_row,
                source="heap",
                fitness_override=heap_best[0] if len(heap_best) >= 1 else None,
            )
            if normalized_heap is not None:
                candidates.append(normalized_heap)

        if not candidates:
            return {}

        source_priority = {
            "ranked": 3,
            "global_snapshot": 2,
            "heap": 1,
        }
        return max(
            candidates,
            key=lambda row: (
                _finite_fitness(row.get("fitness", float("-inf"))),
                int(source_priority.get(str(row.get("source", "")), 0)),
            ),
        )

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
                "pre_contact_velocity_scale",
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

            preset_token = ui_defaults.canonical_noise_quality_preset(config.get("noise_quality_preset"))
            preset_scales = noise_quality_preset_scales(preset_token)
            any_active = any(float(v) > 0.0 for v in preset_scales.values())
            self.state.sensor_noise_master_enabled = bool(any_active)
            for component_key, scale_value in preset_scales.items():
                scale_float = float(scale_value)
                setattr(self.state, f"sensor_noise_{component_key}_enabled", bool(scale_float > 0.0))
                setattr(self.state, f"sensor_noise_{component_key}_scale", scale_float)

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
        return _evaluation_scenario_sequence_impl(candidate, scenario_pool)

    @staticmethod
    def _scenario_duration_s(scenario_id):
        try:
            scenario = get_scenario(str(scenario_id))
        except (KeyError, ValueError):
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

        return _optimization_eval_poll_sleep_s_impl(speed_scale)

    @staticmethod
    def _optimization_segment_wall_timeout_s(sub_segment_duration, speed_scale):
        """Return watchdog timeout that still scales for high speed factors."""

        return _optimization_segment_wall_timeout_s_impl(sub_segment_duration, speed_scale)

    def _parallel_preview_enabled(self):
        """Allow preview evaluation only when a visible runtime is active."""

        with self.state.lock:
            headless_no_render = bool(getattr(self.state, "headless_no_render", False))
        return bool(not headless_no_render)

    @staticmethod
    def _parallel_preview_should_run(batch_index, total_batches):
        """Allow preview on every batch of each generation."""

        _ = batch_index
        _ = total_batches
        return True

    @staticmethod
    def _controller_compute_stage_ms(debug_info):
        """Extract controller compute duration estimate in milliseconds."""

        return _controller_compute_stage_ms_impl(debug_info)

    def _optimization_external_stop_requested(self):
        """Return True when an out-of-band stop event has been signaled."""

        stop_event = getattr(self, "_optimization_stop_event", None)
        if stop_event is None:
            return False
        try:
            return bool(stop_event.is_set())
        except (RuntimeError, AttributeError):
            return False

    def _evaluate_candidate(self, candidate, baseline_overrides, *, scenario_pool=None, rng=None):
        """Dispatch candidate evaluation to event-driven or polling path."""
        if getattr(self.state, '_headless', False):
            return self._evaluate_candidate_event_driven(candidate, baseline_overrides, scenario_pool=scenario_pool, rng=rng)
        return self._evaluate_candidate_polling(candidate, baseline_overrides, scenario_pool=scenario_pool, rng=rng)

    def _evaluate_candidate_polling(self, candidate, baseline_overrides, *, scenario_pool=None, rng=None):
        _ = rng
        eval_wall_start_s = float(time.perf_counter())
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
        warmup_duration = float(np.clip(
            float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MAX", 5.0),
        ))

        force_errors = []
        ideal_input_gaps = []
        overshoots = []
        command_efforts = []
        controller_compute_ms_values = []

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

            external_stop_requested = bool(self._optimization_external_stop_requested())
            with self.state.lock:
                if external_stop_requested:
                    self.state.optimization_stop_requested = True
                if bool(getattr(self.state, "optimization_stop_requested", False)):
                    eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
                    return float("-inf"), {
                        "stopped": True,
                        "eval_wall_s": float(eval_wall_s),
                        "eval_wall_per_sim_s": float(0.0),
                    }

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

            # Require at least one post-reset telemetry update before
            # anchoring segment timing to avoid stale pre-reset samples.
            with self.state.lock:
                post_reset_debug_seq = int(getattr(self.state, "optimization_debug_update_seq", 0) or 0)

            wall_deadline = time.perf_counter() + max(
                self._optimization_segment_wall_timeout_s(
                    sub_segment_duration,
                    speed_scale,
                ),
                float(sub_segment_duration) * 2.0,
            )
            debug_event = getattr(self.state, "optimization_debug_update_event", None)
            if isinstance(debug_event, threading.Event):
                debug_event.clear()
            sim_start = None
            sim_elapsed = 0.0
            hit_wall_deadline = False
            last_debug_seq = -1

            while True:
                external_stop_requested = bool(self._optimization_external_stop_requested())
                with self.state.lock:
                    if external_stop_requested:
                        self.state.optimization_stop_requested = True
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
                        return float("-inf"), {
                            "stopped": True,
                            "eval_wall_s": float(eval_wall_s),
                            "eval_wall_per_sim_s": float(
                                eval_wall_s / max(1e-9, float(total_sim_elapsed))
                            ),
                        }
                    dbg = getattr(self.state, "debug_info", {}) or {}
                    dbg_seq = int(getattr(self.state, "optimization_debug_update_seq", 0) or 0)
                    sim_now = float(dbg.get("sim_time_s", 0.0) or 0.0)
                    target = float(dbg.get("target_force", 0.0) or 0.0)
                    controller_input = float(dbg.get("smart_force", 0.0) or 0.0)
                    ideal_force = float(dbg.get("ideal_force", 0.0) or 0.0)
                    grip_cmd = abs(float(dbg.get("grip_cmd", 0.0) or 0.0))

                if sim_start is None:
                    if dbg_seq <= post_reset_debug_seq:
                        if time.perf_counter() >= wall_deadline:
                            hit_wall_deadline = True
                            break
                        if isinstance(debug_event, threading.Event):
                            debug_event.wait(timeout=poll_sleep_s)
                            debug_event.clear()
                        else:
                            time.sleep(poll_sleep_s)
                        continue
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
                        controller_compute_ms_values.append(
                            self._controller_compute_stage_ms(dbg)
                        )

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
            eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
            eval_wall_per_sim_s = float(eval_wall_s / max(1e-9, float(total_sim_elapsed)))
            return -1e6, {
                "mean_abs_error": float("inf"),
                "mean_abs_ideal_input_gap": float("inf"),
                "mean_overshoot": float("inf"),
                "std_abs_error": float("inf"),
                "mean_abs_command": float("inf"),
                "mean_controller_compute_ms": float("inf"),
                "eval_scenario_id": str(eval_scenarios[0]),
                "eval_scenario_ids": list(eval_scenarios),
                "scenario_rollovers": int(rolled_segments),
                "eval_wall_s": float(eval_wall_s),
                "eval_wall_per_sim_s": float(eval_wall_per_sim_s),
                "eval_sample_count": int(len(force_errors)),
            }

        weights = resolve_fitness_weights(self)
        fitness, metrics = compute_fitness_score(
            force_errors, ideal_input_gaps, overshoots,
            command_efforts, controller_compute_ms_values, weights,
            manufacturing_cost_usd=candidate_manufacturing_cost(candidate),
        )
        eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
        eval_wall_per_sim_s = float(eval_wall_s / max(1e-9, float(total_sim_elapsed)))
        metrics.update({
            "warmup_duration_s": float(warmup_duration),
            "eval_scenario_id": str(eval_scenarios[0]),
            "eval_scenario_ids": list(eval_scenarios),
            "scenario_rollovers": int(rolled_segments),
            "eval_sim_covered_s": float(total_sim_elapsed),
            "eval_wall_s": float(eval_wall_s),
            "eval_wall_per_sim_s": float(eval_wall_per_sim_s),
            "eval_sample_count": int(len(force_errors)),
        })
        return fitness, metrics

    def _evaluate_candidate_event_driven(self, candidate, baseline_overrides, *, scenario_pool=None, rng=None):
        """Event-driven candidate evaluation using inline FitnessAccumulator.

        The physics thread records per-step metrics directly into the
        accumulator and signals completion via a threading.Event, replacing
        the sleep-based polling loop used in the UI path.
        """
        from robot_grasp.optimization.fitness_accumulator import FitnessAccumulator

        _ = rng
        eval_wall_start_s = float(time.perf_counter())
        eval_scenarios = self._evaluation_scenario_sequence(candidate, scenario_pool)

        speed_scale = float(np.clip(
            float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
            ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
            ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
        ))
        scenario_budgets = [self._scenario_eval_budget_s(scenario_id) for scenario_id in eval_scenarios]
        eval_duration = float(max(1e-3, sum(float(v) for v in scenario_budgets)))
        warmup_duration = float(np.clip(
            float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MIN", 0.0),
            getattr(ui_defaults, "OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MAX", 5.0),
        ))

        total_sim_elapsed = 0.0
        rolled_segments = 0
        all_accumulators = []

        for idx, eval_scenario_id in enumerate(eval_scenarios):
            budget_s = float(scenario_budgets[idx])
            if budget_s <= 1e-6:
                continue

            external_stop_requested = bool(self._optimization_external_stop_requested())
            with self.state.lock:
                if external_stop_requested:
                    self.state.optimization_stop_requested = True
                if bool(getattr(self.state, "optimization_stop_requested", False)):
                    self.state.clear_eval()
                    eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
                    return float("-inf"), {
                        "stopped": True,
                        "eval_wall_s": float(eval_wall_s),
                        "eval_wall_per_sim_s": 0.0,
                    }

            eval_candidate = dict(candidate)
            eval_candidate["scenario_id"] = str(eval_scenario_id)
            self._apply_candidate_to_runtime(eval_candidate, baseline_overrides, use_ui_reset=False)
            if not self._wait_for_optimization_runtime_reset(timeout_s=12.0):
                self.state.clear_eval()
                raise RuntimeError(
                    "Optimization runtime reset timed out. Strict sensor resolution likely rejected an invalid sensor model configuration."
                )

            # Warmup offset: only skip warmup for the first scenario segment.
            segment_warmup = warmup_duration if total_sim_elapsed == 0.0 else 0.0
            accumulator = FitnessAccumulator(warmup_sim_time=segment_warmup)
            done_event = threading.Event()

            self.state.start_eval(budget_s, accumulator, done_event)

            wait_timeout = float(max(0.4, (budget_s / max(1e-6, speed_scale)) * 3.0))
            completed = done_event.wait(timeout=wait_timeout)

            self.state.clear_eval()

            if completed:
                total_sim_elapsed += budget_s
            else:
                total_sim_elapsed += budget_s * 0.5
                rolled_segments += 1

            all_accumulators.append(accumulator)

        # Merge metrics from all scenario accumulators.
        force_errors = []
        ideal_input_gaps = []
        overshoots = []
        command_efforts = []
        controller_compute_ms_values = []
        for acc in all_accumulators:
            force_errors.extend(acc.force_errors)
            ideal_input_gaps.extend(acc.ideal_input_gaps)
            overshoots.extend(acc.overshoots)
            command_efforts.extend(acc.command_efforts)
            controller_compute_ms_values.extend(acc.controller_compute_ms_values)

        if not force_errors:
            eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
            eval_wall_per_sim_s = float(eval_wall_s / max(1e-9, float(total_sim_elapsed)))
            return -1e6, {
                "mean_abs_error": float("inf"),
                "mean_abs_ideal_input_gap": float("inf"),
                "mean_overshoot": float("inf"),
                "std_abs_error": float("inf"),
                "mean_abs_command": float("inf"),
                "mean_controller_compute_ms": float("inf"),
                "eval_scenario_id": str(eval_scenarios[0]),
                "eval_scenario_ids": list(eval_scenarios),
                "scenario_rollovers": int(rolled_segments),
                "eval_wall_s": float(eval_wall_s),
                "eval_wall_per_sim_s": float(eval_wall_per_sim_s),
                "eval_sample_count": 0,
            }

        weights = resolve_fitness_weights(self)
        fitness, metrics = compute_fitness_score(
            force_errors, ideal_input_gaps, overshoots,
            command_efforts, controller_compute_ms_values, weights,
            manufacturing_cost_usd=candidate_manufacturing_cost(candidate),
        )
        eval_wall_s = float(max(0.0, time.perf_counter() - eval_wall_start_s))
        eval_wall_per_sim_s = float(eval_wall_s / max(1e-9, float(total_sim_elapsed)))
        metrics.update({
            "warmup_duration_s": float(warmup_duration),
            "eval_scenario_id": str(eval_scenarios[0]),
            "eval_scenario_ids": list(eval_scenarios),
            "scenario_rollovers": int(rolled_segments),
            "eval_sim_covered_s": float(total_sim_elapsed),
            "eval_wall_s": float(eval_wall_s),
            "eval_wall_per_sim_s": float(eval_wall_per_sim_s),
            "eval_sample_count": int(len(force_errors)),
        })
        return fitness, metrics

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
        noise_quality_cfg=None,
    ):
        return _random_candidate_impl(
            rng, sensor_groups, families, scenarios,
            young_range, damping_range, poisson_range,
            material_cfg, controller_cfg,
            noise_quality_cfg=noise_quality_cfg,
        )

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
        noise_quality_cfg=None,
        evolve_family: bool = False,
    ):
        mutation_ratio = float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO))
        return _mutate_candidate_impl(
            rng, base, sensor_groups, families, scenarios,
            young_range, damping_range, poisson_range,
            material_cfg, controller_cfg, mutation_ratio,
            noise_quality_cfg=noise_quality_cfg,
            evolve_family=evolve_family,
        )

    @staticmethod
    def _continuous_gene_specs(young_range, damping_range, poisson_range, material_cfg, controller_cfg):
        return continuous_gene_specs(young_range, damping_range, poisson_range, material_cfg, controller_cfg)

    @staticmethod
    def _candidate_to_vector(candidate, specs):
        return candidate_to_vector(candidate, specs)

    @staticmethod
    def _vector_to_candidate(base_candidate, specs, vec):
        return vector_to_candidate(base_candidate, specs, vec)

    @staticmethod
    def _psd_covariance(cov, diag_floor):
        return psd_covariance(cov, diag_floor)

    def _cmaes_next_generation_multi_family(
        self,
        rng,
        scored_by_family,
        pop_size,
        elite_count,
        active_families,
        sensor_groups,
        scenarios,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
        cma_states,
        noise_quality_cfg=None,
    ):
        mutation_ratio = float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO))
        cma_params = resolve_cma_params(self)
        session_seed = int(getattr(self, "optimization_seed", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_SEED", 0)))
        return _cmaes_next_generation_multi_family_impl(
            rng, scored_by_family, pop_size, elite_count,
            active_families, sensor_groups, scenarios,
            young_range, damping_range, poisson_range,
            material_cfg, controller_cfg,
            cma_states, cma_params, mutation_ratio,
            noise_quality_cfg=noise_quality_cfg,
            session_seed=session_seed,
        )

    def _cmaes_next_generation_with_family_gene(
        self,
        rng,
        scored,
        pop_size,
        elite_count,
        active_families,
        sensor_groups,
        scenarios,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
        cma_state,
        noise_quality_cfg=None,
    ):
        mutation_ratio = float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO))
        cma_params = resolve_cma_params(self)
        return _cmaes_next_generation_with_family_gene_impl(
            rng,
            scored,
            pop_size,
            elite_count,
            active_families,
            sensor_groups,
            scenarios,
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
            controller_cfg,
            cma_state,
            cma_params,
            mutation_ratio,
            noise_quality_cfg=noise_quality_cfg,
        )

    def _wait_for_optimization_runtime_reset(self, timeout_s=12.0):
        deadline = time.perf_counter() + float(max(0.1, timeout_s))
        reset_event = getattr(self.state, "optimization_runtime_reset_event", None)
        if isinstance(reset_event, threading.Event):
            while time.perf_counter() < deadline:
                external_stop_requested = bool(self._optimization_external_stop_requested())
                with self.state.lock:
                    if not bool(getattr(self.state, "reset_flag", False)):
                        return True
                    if external_stop_requested:
                        self.state.optimization_stop_requested = True
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        return False
                wait_s = min(0.05, max(1e-3, deadline - time.perf_counter()))
                if reset_event.wait(timeout=wait_s):
                    with self.state.lock:
                        return (not bool(getattr(self.state, "reset_flag", False)))
            return False

        while time.perf_counter() < deadline:
            external_stop_requested = bool(self._optimization_external_stop_requested())
            with self.state.lock:
                if not bool(getattr(self.state, "reset_flag", False)):
                    return True
                if external_stop_requested:
                    self.state.optimization_stop_requested = True
                if bool(getattr(self.state, "optimization_stop_requested", False)):
                    return False
            time.sleep(0.01)
        return False

    def _run_optimization_worker(
        self,
        progress_callback=None,
        raise_on_failure=False,
        result_name_override=None,
        apply_best_on_finish=True,
        grid_metadata=None,
    ):
        def _emit_progress(payload):
            if not callable(progress_callback):
                return
            try:
                progress_callback(dict(payload or {}))
            except (TypeError, ValueError, RuntimeError):
                log_event(logger, logging.DEBUG, "progress_callback_failed", "Optimization progress callback failed")

        def _safe_metric(raw_value):
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                return None
            if not np.isfinite(value):
                return None
            return float(value)

        rng = random.Random()
        optimization_seed = int(getattr(self, "optimization_seed", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_SEED", 0)))
        if optimization_seed != 0:
            rng = random.Random(optimization_seed)
            log_event("optimization.seeded_rng", seed=optimization_seed)
        with self.state.lock:
            baseline = {
                "xml_file": str(getattr(self.state, "xml_file", ui_defaults.DEFAULT_XML_FILE) or ui_defaults.DEFAULT_XML_FILE),
                "active_profile": str(getattr(self.state, "active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME) or ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME),
                "sensor_model_overrides": {
                    str(k): dict(v)
                    for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                    if isinstance(k, str) and isinstance(v, dict)
                },
                "scenario_id": str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID)),
                "scenario_runtime_tuning": {
                    str(k): dict(v)
                    for k, v in dict(getattr(self.state, "scenario_runtime_tuning", {}) or {}).items()
                    if isinstance(k, str) and isinstance(v, dict)
                },
                "scenario_end_time_s": float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
                "grasped_object_material_preset": str(
                    ui_defaults.canonical_object_material_preset(
                        getattr(self.state, "grasped_object_material_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
                    )
                ),
                "grasped_object_material_override_params": dict(
                    getattr(self.state, "grasped_object_material_override_params", {}) or {}
                ),
                "grasped_object_shape": str(
                    ui_defaults.canonical_object_shape(
                        getattr(self.state, "grasped_object_shape", getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube"))
                    )
                ),
                "grasped_object_size_preset": str(
                    ui_defaults.canonical_object_size_preset(
                        getattr(self.state, "grasped_object_size_preset", getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium"))
                    )
                ),
                "grasped_object_mass_kg": float(
                    ui_defaults.canonical_object_mass_kg(
                        getattr(self.state, "grasped_object_mass_kg", getattr(ui_defaults, "DEFAULT_OBJECT_MASS_KG", 0.01))
                    )
                ),
                "grasped_object_mesh": str(
                    ui_defaults.canonical_object_mesh(
                        getattr(self.state, "grasped_object_mesh", getattr(ui_defaults, "DEFAULT_OBJECT_MESH", ""))
                    )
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
                "pre_contact_velocity_scale": float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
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
            self.state.optimization_speed_scale = float(np.clip(
                float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
                ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
                ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
            ))
            self.state.optimization_running = True
            self.state.optimization_stop_requested = False
            self.state.optimization_status = "running generation 0"
            self.state.optimization_generation = 0
            self.state.optimization_total_generations = 0
            self.state.optimization_best_fitness = float("-inf")
            self.state.sensor_model_strict_mode = bool(getattr(self, "optimization_sensor_model_strict_mode", True))
            self.state.controller_input_filter_enabled = True
            self.state.optimization_generation_duration_history.clear()
            self.state.optimization_generation_history.clear()
            self.state.optimization_best_history.clear()
            self.state.optimization_batch_best_history.clear()
            self.state.optimization_best_candidates = []
            self.state.optimization_per_family_stats = {}
            self.state.optimization_per_family_best_history = {}

        _emit_progress({
            "generation": 0,
            "status": "running generation 0",
            "best_fitness": float("-inf"),
            "generation_mean": None,
            "generation_best": None,
            "done": False,
        })

        tip_sensors = self._tip_sensors_for_current_xml()
        selected_tips = self._parse_selected_tip_sensors("", tip_sensors)
        self.optimization_link_selected_tips = True
        sensor_groups = [selected_tips] if selected_tips else [[]]

        families = self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", ""))
        sensor_family_evolution_mode = self._sensor_family_evolution_mode()
        evolve_sensor_family = self._optimization_evolves_sensor_family()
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
                selected_controller_genes = set(CONTROLLER_GENE_ORDER)
            # Keep sampling and LPF alpha in controller coevolution by default.
            selected_controller_genes.update({"controller_sampling_rate_hz", "controller_input_filter_alpha"})
            ordered_genes = [g for g in CONTROLLER_GENE_ORDER if g in selected_controller_genes]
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
            "pre_contact_velocity_scale": self._clip_range(
                getattr(self, "optimization_pre_contact_velocity_scale_min", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN),
                getattr(self, "optimization_pre_contact_velocity_scale_max", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX),
                getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MIN", 0.01),
                getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX", 3.0),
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
            "fixed_manual": self._controller_fixed_manual_from_baseline(baseline),
        }
        material_mode = self._selected_material_mode(getattr(self, "optimization_material_mode", "continuous"))
        material_range_scope = self._selected_material_range_scope(
            getattr(self, "optimization_material_range_scope", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_RANGE_SCOPE", "general"))
        )
        material_preset_scope = self._selected_material_preset_scope(
            getattr(self, "optimization_material_preset_scope", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESET_SCOPE", "general"))
        )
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
        material_family_ranges = self._optimization_material_family_ranges_for_selection(families) if material_range_scope == "specific" else {}
        material_family_presets = self._optimization_material_family_presets_for_selection(families) if material_preset_scope == "specific" else {}
        material_cfg = {
            "enabled": bool(getattr(self, "optimization_coevolve_material", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True))),
            "mode": material_mode,
            "range_scope": material_range_scope,
            "family_ranges": material_family_ranges,
            "preset_scope": material_preset_scope,
            "family_presets": material_family_presets,
            "tip_body": material_tip_body,
            "presets": list(material_profiles),
            "object_presets": list(object_material_presets),
            "fixed_profile": fixed_material_profile,
            "fixed_object_preset": fixed_object_material_preset,
            "fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
            "fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
            "fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
        }

        noise_quality_cfg = self._build_optimization_noise_quality_cfg()

        evolution_spec = self._optimization_evolution_spec(
            sensor_groups=sensor_groups,
            families=families,
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            noise_quality_cfg=noise_quality_cfg,
            evolve_family=evolve_sensor_family,
        )
        evolution_category_counts = {
            str(param): {str(category): 0 for category in list(categories or [])}
            for param, categories in dict(evolution_spec.get("categorical_values", {}) or {}).items()
        }
        evaluated_individuals = 0

        pop_size = int(np.clip(
            int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            ui_defaults.OPTIMIZATION_POPULATION_SIZE_MIN,
            ui_defaults.OPTIMIZATION_POPULATION_SIZE_MAX,
        ))

        with self.state.lock:
            visible_maxlen = int(getattr(self.state.optimization_generation_history, "maxlen", 500) or 500)
            history_context = max(0, int(pop_size) - 1)
            evolution_maxlen = int(visible_maxlen + history_context)
            self.state.optimization_individual_index_history = collections.deque(maxlen=evolution_maxlen)
            self.state.optimization_individual_family_history = collections.deque(maxlen=evolution_maxlen)
            self.state.optimization_evolved_numeric_history = {
                str(k): collections.deque(maxlen=evolution_maxlen)
                for k in dict(evolution_spec.get("numeric_bounds", {}) or {}).keys()
            }
            self.state.optimization_evolved_categorical_fraction_history = {
                str(param): {
                    str(category): collections.deque(maxlen=evolution_maxlen)
                    for category in list(categories or [])
                }
                for param, categories in dict(evolution_spec.get("categorical_values", {}) or {}).items()
            }
            self.state.optimization_evolved_categorical_raw_history = {
                str(param): collections.deque(maxlen=evolution_maxlen)
                for param in dict(evolution_spec.get("categorical_values", {}) or {}).keys()
            }
            self.state.optimization_evolved_categorical_window_history = {
                str(param): collections.deque(maxlen=pop_size)
                for param in dict(evolution_spec.get("categorical_values", {}) or {}).keys()
            }
        generations = int(np.clip(
            int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)),
            ui_defaults.OPTIMIZATION_GENERATIONS_MIN,
            ui_defaults.OPTIMIZATION_GENERATIONS_MAX,
        ))
        with self.state.lock:
            self.state.optimization_total_generations = int(generations)
        elite_count = int(np.clip(
            int(getattr(self, "optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)),
            ui_defaults.OPTIMIZATION_ELITE_COUNT_MIN,
            pop_size,
        ))
        parallel_workers = self._normalize_optimization_parallel_workers(
            getattr(
                self,
                "optimization_parallel_workers",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1),
            ),
            pop_size,
        )
        if int(getattr(self, "optimization_parallel_workers", parallel_workers)) != int(parallel_workers):
            self.optimization_parallel_workers = int(parallel_workers)
            self._save_optimization_preferences()
        optimization_algorithm = self._selected_optimization_algorithm(
            getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga"))
        )

        active_families = [str(f) for f in list(families or []) if str(f)]
        if not active_families:
            raise ValueError("optimization requires at least one active sensor family")
        population = []
        if evolve_sensor_family:
            for _ in range(int(pop_size)):
                population.append(
                    self._random_candidate(
                        rng,
                        sensor_groups,
                        active_families,
                        scenarios,
                        young_range,
                        damping_range,
                        poisson_range,
                        material_cfg,
                        controller_cfg,
                        noise_quality_cfg=noise_quality_cfg,
                    )
                )
        else:
            # Build initial population balanced across active sensor families so
            # each family's CMA-ES starts with its own evidence (no inter-family
            # genome leakage).
            family_splits = split_population_across_families(pop_size, active_families)
            for fam, fam_pop in family_splits.items():
                for _ in range(int(fam_pop)):
                    population.append(
                        self._random_candidate(
                            rng,
                            sensor_groups,
                            [fam],
                            scenarios,
                            young_range,
                            damping_range,
                            poisson_range,
                            material_cfg,
                            controller_cfg,
                            noise_quality_cfg=noise_quality_cfg,
                        )
                    )

        global_scored_top_k = int(ui_defaults.OPTIMIZATION_RESULT_TOP_K)
        global_scored_heap = []  # min-heap of (fitness, insertion_order, row)
        global_scored_insert_seq = 0
        global_best_row = {}
        global_best_fitness = float("-inf")
        per_family_best_rows: dict[str, dict] = {}
        total_evaluated_count = 0
        cma_state_key = "family_gene" if evolve_sensor_family else ""
        cma_states: dict[str, dict] = ({cma_state_key: {}} if evolve_sensor_family else {fam: {} for fam in active_families})

        def _record_per_family_best_row(row: dict) -> None:
            """Record the highest-fitness evaluated row for its sensor family."""

            candidate = row.get("candidate")
            if not isinstance(candidate, dict):
                return
            family = str(candidate.get("family", "") or "").strip()
            if not family:
                return
            try:
                fitness = float(row.get("fitness", float("-inf")))
            except (TypeError, ValueError):
                return
            current = per_family_best_rows.get(family)
            current_fitness = float(current.get("fitness", float("-inf"))) if current else float("-inf")
            if fitness <= current_fitness:
                return
            metrics = row.get("metrics")
            per_family_best_rows[family] = {
                "candidate": dict(candidate),
                "fitness": float(fitness),
                "metrics": dict(metrics) if isinstance(metrics, dict) else {},
                "generation": int(row.get("generation", 0) or 0),
            }
        convergence_detector = ConvergenceDetector(
            fitness_tolerance=float(getattr(
                self, "optimization_convergence_fitness_tolerance",
                ConvergenceDetector.__init__.__defaults__[0] if ConvergenceDetector.__init__.__defaults__ else 1e-4,
            ) if hasattr(self, "optimization_convergence_fitness_tolerance") else 1e-4),
            patience=int(getattr(
                self, "optimization_convergence_patience", 5,
            ) if hasattr(self, "optimization_convergence_patience") else 5),
            max_condition_number=float(getattr(
                self, "optimization_convergence_max_condition_number", 1e6,
            ) if hasattr(self, "optimization_convergence_max_condition_number") else 1e6),
            min_generations=int(getattr(
                self, "optimization_convergence_min_generations", 10,
            ) if hasattr(self, "optimization_convergence_min_generations") else 10),
        )
        early_stopped = False
        worker_pool = None
        worker_stop_event = None
        self._optimization_stop_event = None
        run_wall_start_s = float(time.perf_counter())
        worker_pool_init_wall_s = 0.0
        parallel_preview_enabled = False
        parallel_batch_count = 0
        parallel_submit_wall_s = 0.0
        parallel_future_wait_wall_s = 0.0
        parallel_preview_eval_runs = 0
        parallel_preview_eval_wall_s = 0.0
        candidate_eval_wall_s_values = []
        candidate_wall_per_sim_s_values = []
        candidate_controller_compute_ms_values = []
        worker_error_count = 0
        generation_runtime_metrics = []
        display_first_batch_random = True
        previous_batch_best_candidate = None
        failed_exc = None

        # Compute per-worker wall timeout for future collection (Prompt 2A).
        scenario_budgets = [self._scenario_eval_budget_s(s) for s in scenarios]
        total_budget_s = float(max(1e-3, sum(float(v) for v in scenario_budgets)))
        speed_scale = float(np.clip(
            float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
            ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
            ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
        ))
        worker_timeout_s = float(max(30.0, self._optimization_segment_wall_timeout_s(total_budget_s, speed_scale) * 3.0))

        try:
            if int(parallel_workers) > 1:
                from robot_grasp.ui.dashboard.analysis.workers import (
                    _parallel_batch_worker_evaluate,
                    _parallel_batch_worker_init,
                )
                worker_config = dict(self._optimization_preferences_payload())
                worker_config["controller_type"] = str(baseline.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE))
                worker_config["target_force"] = float(baseline.get("target_force", ui_defaults.DEFAULT_TARGET_FORCE))
                worker_config["active_profile"] = str(
                    baseline.get("active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME)
                )
                worker_stop_event = multiprocessing.Event()
                self._optimization_stop_event = worker_stop_event
                worker_pool_init_start_s = float(time.perf_counter())
                worker_pool = ProcessPoolExecutor(
                    max_workers=int(parallel_workers),
                    initializer=_parallel_batch_worker_init,
                    initargs=(worker_config, dict(baseline), worker_stop_event),
                )
                worker_pool_init_wall_s = float(max(0.0, time.perf_counter() - worker_pool_init_start_s))
                parallel_preview_enabled = bool(self._parallel_preview_enabled())
            for gen_idx in range(1, generations + 1):
                with self.state.lock:
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        break
                    self.state.optimization_generation = gen_idx
                    self.state.optimization_total_generations = int(generations)
                    self.state.optimization_status = f"running generation {gen_idx}/{generations}"

                scored = []
                generation_wall_start_s = float(time.perf_counter())
                generation_parallel_batches = 0
                generation_submit_wall_s = 0.0
                generation_future_wait_wall_s = 0.0
                generation_preview_eval_runs = 0
                generation_preview_eval_wall_s = 0.0
                generation_worker_error_start = int(worker_error_count)
                generation_candidate_eval_wall_s_values = []
                generation_candidate_wall_per_sim_s_values = []
                generation_candidate_controller_compute_ms_values = []
                if worker_pool is not None:
                    gen_candidates = [dict(c) for c in population]

                    # Split into batches sized to the worker pool so every
                    # batch gets its own preview simulation on the UI thread.
                    batch_size = max(1, int(parallel_workers))
                    batches = [
                        gen_candidates[i : i + batch_size]
                        for i in range(0, len(gen_candidates), batch_size)
                    ]
                    total_batches = len(batches)

                    gen_stop_requested = False
                    for batch_idx, batch_candidates in enumerate(batches):
                        if gen_stop_requested:
                            break

                        parallel_batch_count += 1
                        generation_parallel_batches += 1

                        with self.state.lock:
                            if bool(getattr(self.state, "optimization_stop_requested", False)):
                                gen_stop_requested = True
                                break
                            self.state.optimization_status = (
                                f"running generation {gen_idx}/{generations} "
                                f"batch {batch_idx + 1}/{total_batches}"
                            )

                        # Preview: run one simulation per batch while workers evaluate.
                        preview_candidate = None
                        if parallel_preview_enabled:
                            if display_first_batch_random:
                                preview_candidate = dict(rng.choice(batch_candidates))
                                display_first_batch_random = False
                            elif isinstance(previous_batch_best_candidate, dict) and previous_batch_best_candidate:
                                preview_candidate = dict(previous_batch_best_candidate)
                            else:
                                preview_candidate = dict(rng.choice(batch_candidates))

                        submit_start_s = float(time.perf_counter())
                        future_to_candidate = {}
                        for candidate in batch_candidates:
                            fut = worker_pool.submit(
                                _parallel_batch_worker_evaluate,
                                {
                                    "candidate": dict(candidate),
                                    "scenario_pool": list(scenarios),
                                },
                            )
                            future_to_candidate[fut] = candidate
                        submit_elapsed_s = float(max(0.0, time.perf_counter() - submit_start_s))
                        parallel_submit_wall_s += submit_elapsed_s
                        generation_submit_wall_s += submit_elapsed_s

                        # Run preview evaluation concurrently while workers execute.
                        if preview_candidate:
                            preview_start_s = float(time.perf_counter())
                            preview_completed = False
                            try:
                                self._evaluate_candidate(
                                    preview_candidate,
                                    baseline["sensor_model_overrides"],
                                    scenario_pool=scenarios,
                                    rng=rng,
                                )
                                preview_completed = True
                            except (RuntimeError, ValueError, TypeError):
                                log_event(logger, logging.DEBUG, "preview_eval_failed", "Preview candidate evaluation failed")
                            preview_elapsed_s = float(max(0.0, time.perf_counter() - preview_start_s))
                            parallel_preview_eval_runs += 1
                            generation_preview_eval_runs += 1
                            parallel_preview_eval_wall_s += preview_elapsed_s
                            generation_preview_eval_wall_s += preview_elapsed_s

                            # Pause preview at scenario boundary from the physics
                            # thread instead of hard toggling mode here.
                            if preview_completed:
                                with self.state.lock:
                                    self.state.optimization_preview_done = True

                        # Collect results for this batch via as_completed.
                        for future in as_completed(future_to_candidate, timeout=worker_timeout_s):
                            candidate = future_to_candidate[future]
                            wait_start_s = float(time.perf_counter())
                            try:
                                worker_row = future.result() or {}
                            except (RuntimeError, ValueError, TypeError, OSError) as exc:
                                worker_row = {
                                    "candidate": dict(candidate),
                                    "fitness": float("-inf"),
                                    "metrics": {"worker_error": str(exc)},
                                }
                            wait_elapsed_s = float(max(0.0, time.perf_counter() - wait_start_s))
                            parallel_future_wait_wall_s += wait_elapsed_s
                            generation_future_wait_wall_s += wait_elapsed_s

                            row_candidate = worker_row.get("candidate") or candidate
                            row_metrics = worker_row.get("metrics") or {}
                            row = {
                                "candidate": row_candidate,
                                "fitness": float(worker_row.get("fitness", float("-inf"))),
                                "metrics": row_metrics,
                                "generation": gen_idx,
                            }
                            if str(row_metrics.get("worker_error", "") or "").strip():
                                worker_error_count += 1
                            eval_wall_s = _safe_metric(row_metrics.get("eval_wall_s", None))
                            if eval_wall_s is not None:
                                candidate_eval_wall_s_values.append(float(eval_wall_s))
                                generation_candidate_eval_wall_s_values.append(float(eval_wall_s))
                            eval_wall_per_sim_s = _safe_metric(row_metrics.get("eval_wall_per_sim_s", None))
                            if eval_wall_per_sim_s is not None:
                                candidate_wall_per_sim_s_values.append(float(eval_wall_per_sim_s))
                                generation_candidate_wall_per_sim_s_values.append(float(eval_wall_per_sim_s))
                            controller_compute_ms = _safe_metric(row_metrics.get("mean_controller_compute_ms", None))
                            if controller_compute_ms is not None:
                                candidate_controller_compute_ms_values.append(float(controller_compute_ms))
                                generation_candidate_controller_compute_ms_values.append(float(controller_compute_ms))

                            scored.append(row)
                            _fitness = float(row.get("fitness", float("-inf")))
                            if len(global_scored_heap) < global_scored_top_k:
                                heapq.heappush(global_scored_heap, (_fitness, global_scored_insert_seq, row))
                            elif _fitness > global_scored_heap[0][0]:
                                heapq.heapreplace(global_scored_heap, (_fitness, global_scored_insert_seq, row))
                            global_scored_insert_seq += 1
                            if _fitness > float(global_best_fitness):
                                global_best_fitness = float(_fitness)
                                global_best_row = {
                                    "candidate": dict(row.get("candidate", {}) or {}),
                                    "fitness": float(_fitness),
                                    "metrics": dict(row.get("metrics", {}) or {}),
                                    "generation": int(row.get("generation", gen_idx) or gen_idx),
                                }
                            _record_per_family_best_row(row)
                            evaluated_individuals = self._record_optimization_individual_evolution(
                                dict(row_candidate),
                                evolution_spec,
                                evaluated_individuals,
                                pop_size,
                            )

                            # Check stop between completions and propagate to workers.
                            with self.state.lock:
                                if bool(getattr(self.state, "optimization_stop_requested", False)):
                                    gen_stop_requested = True
                                    if worker_stop_event is not None:
                                        worker_stop_event.set()
                                    for remaining_future in future_to_candidate:
                                        remaining_future.cancel()
                                    break

                        # Record batch best for preview candidate and history.
                        batch_scored = [r for r in scored if r.get("generation") == gen_idx]
                        if batch_scored:
                            batch_scored.sort(
                                key=lambda r: float(r.get("fitness", float("-inf"))),
                                reverse=True,
                            )
                            batch_best_row = batch_scored[0]
                            previous_batch_best_candidate = batch_best_row.get("candidate") or {}
                            with self.state.lock:
                                self.state.optimization_batch_best_history.append(
                                    {
                                        "candidate": dict(batch_best_row.get("candidate") or {}),
                                        "fitness": float(batch_best_row.get("fitness", float("-inf"))),
                                        "metrics": dict(batch_best_row.get("metrics") or {}),
                                        "generation": int(gen_idx),
                                        "batch_index": int(batch_idx + 1),
                                    }
                                )

                    with self.state.lock:
                        if not bool(getattr(self.state, "optimization_stop_requested", False)):
                            self.state.optimization_status = (
                                f"running generation {gen_idx}/{generations}"
                            )

                    if gen_stop_requested:
                        break
                else:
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
                        eval_scenario = str((metrics or {}).get("eval_scenario_id", "") or "")
                        if eval_scenario:
                            row_candidate["scenario_id"] = eval_scenario
                        row_metrics = metrics or {}
                        row = {
                            "candidate": row_candidate,
                            "fitness": float(fitness),
                            "metrics": row_metrics,
                            "generation": gen_idx,
                        }
                        if str(row_metrics.get("worker_error", "") or "").strip():
                            worker_error_count += 1
                        eval_wall_s = _safe_metric(row_metrics.get("eval_wall_s", None))
                        if eval_wall_s is not None:
                            candidate_eval_wall_s_values.append(float(eval_wall_s))
                            generation_candidate_eval_wall_s_values.append(float(eval_wall_s))
                        eval_wall_per_sim_s = _safe_metric(row_metrics.get("eval_wall_per_sim_s", None))
                        if eval_wall_per_sim_s is not None:
                            candidate_wall_per_sim_s_values.append(float(eval_wall_per_sim_s))
                            generation_candidate_wall_per_sim_s_values.append(float(eval_wall_per_sim_s))
                        controller_compute_ms = _safe_metric(row_metrics.get("mean_controller_compute_ms", None))
                        if controller_compute_ms is not None:
                            candidate_controller_compute_ms_values.append(float(controller_compute_ms))
                            generation_candidate_controller_compute_ms_values.append(float(controller_compute_ms))

                        scored.append(row)
                        _fitness = float(row.get("fitness", float("-inf")))
                        if len(global_scored_heap) < global_scored_top_k:
                            heapq.heappush(global_scored_heap, (_fitness, global_scored_insert_seq, row))
                        elif _fitness > global_scored_heap[0][0]:
                            heapq.heapreplace(global_scored_heap, (_fitness, global_scored_insert_seq, row))
                        global_scored_insert_seq += 1
                        if _fitness > float(global_best_fitness):
                            global_best_fitness = float(_fitness)
                            global_best_row = {
                                "candidate": dict(row.get("candidate", {}) or {}),
                                "fitness": float(_fitness),
                                "metrics": dict(row.get("metrics", {}) or {}),
                                "generation": int(row.get("generation", gen_idx) or gen_idx),
                            }
                        _record_per_family_best_row(row)
                        evaluated_individuals = self._record_optimization_individual_evolution(
                            dict(candidate),
                            evolution_spec,
                            evaluated_individuals,
                            pop_size,
                        )

                if not scored:
                    break

                total_evaluated_count += len(scored)

                scored.sort(key=lambda r: float(r.get("fitness", float("-inf"))), reverse=True)
                generation_best = float(scored[0]["fitness"])
                _active_fam_set = set(active_families)
                _active_scored = [r for r in scored if str((r.get("candidate") or {}).get("family", "")) in _active_fam_set]
                generation_mean = float(np.mean([float(r["fitness"]) for r in _active_scored])) if _active_scored else float("-inf")

                if worker_pool is None:
                    generation_best_row = scored[0]
                    with self.state.lock:
                        self.state.optimization_batch_best_history.append(
                            {
                                "candidate": dict(generation_best_row.get("candidate") or {}),
                                "fitness": float(generation_best_row.get("fitness", float("-inf"))),
                                "metrics": dict(generation_best_row.get("metrics") or {}),
                                "generation": int(gen_idx),
                                "batch_index": 1,
                            }
                        )

                with self.state.lock:
                    self.state.optimization_generation_history.append(float(generation_mean))
                    prev_best = float(getattr(self.state, "optimization_best_fitness", float("-inf")))
                    new_best = max(prev_best, generation_best)
                    self.state.optimization_best_fitness = float(new_best)
                    self.state.optimization_best_history.append(float(new_best))

                    # Per-family stats: best fitness, generation, evaluated, σ-proxy.
                    per_family_stats = {}
                    per_family_hist = dict(getattr(self.state, "optimization_per_family_best_history", {}) or {})
                    maxlen = int(getattr(self.state.optimization_generation_history, "maxlen", 500) or 500)
                    fam_partition: dict[str, list] = {f: [] for f in active_families}
                    for item in scored:
                        fam = str(item.get("candidate", {}).get("family", "") or "")
                        if fam in fam_partition:
                            fam_partition[fam].append(item)
                    for fam in active_families:
                        fam_items = fam_partition.get(fam, [])
                        fam_best_row = fam_items[0] if fam_items else None
                        fam_best = float(fam_items[0]["fitness"]) if fam_items else float("-inf")
                        fam_cost = float("nan")
                        if isinstance(fam_best_row, dict):
                            fam_metrics = fam_best_row.get("metrics")
                            if isinstance(fam_metrics, dict):
                                try:
                                    fam_cost = float(fam_metrics.get("manufacturing_cost_usd", float("nan")))
                                except (TypeError, ValueError):
                                    fam_cost = float("nan")
                            if not np.isfinite(fam_cost):
                                fam_candidate = fam_best_row.get("candidate")
                                if isinstance(fam_candidate, dict):
                                    fam_cost = float(candidate_manufacturing_cost(fam_candidate))
                        fam_state = cma_states.get(cma_state_key if evolve_sensor_family else fam, {})
                        cov = fam_state.get("cov") if isinstance(fam_state, dict) else None
                        sigma = float(np.mean(np.diag(np.asarray(cov)))) if cov is not None else float("nan")
                        prev_fam_best = float(per_family_stats.get(fam, {}).get("best_fitness", float("-inf")))
                        gen_best_fam = max(prev_fam_best, fam_best)
                        per_family_stats[fam] = {
                            "best_fitness": float(gen_best_fam),
                            "generation": int(gen_idx),
                            "evaluated": int(len(fam_items)),
                            "solution_cost_usd": float(max(0.0, fam_cost)) if np.isfinite(fam_cost) else float("nan"),
                            "sigma": float(sigma),
                        }
                        fam_deque = per_family_hist.get(fam)
                        if fam_deque is None:
                            fam_deque = collections.deque(maxlen=maxlen)
                            per_family_hist[fam] = fam_deque
                        if np.isfinite(fam_best):
                            fam_deque.append(fam_best)
                    self.state.optimization_per_family_stats = per_family_stats
                    self.state.optimization_per_family_best_history = per_family_hist

                    if global_scored_heap:
                        _heap_best = max(global_scored_heap, key=lambda _it: float(_it[0]))
                        _heap_row = _heap_best[2]
                        self.state.optimization_best_candidates = [{
                            "candidate": dict(_heap_row.get("candidate", {}) or {}),
                            "fitness": float(_heap_row.get("fitness", float("-inf"))),
                            "metrics": dict(_heap_row.get("metrics", {}) or {}),
                            "generation": int(_heap_row.get("generation", gen_idx) or gen_idx),
                        }]

                generation_wall_s = float(max(0.0, time.perf_counter() - generation_wall_start_s))
                generation_runtime_metrics.append(
                    {
                        "generation": int(gen_idx),
                        "wall_s": float(generation_wall_s),
                        "candidate_count": int(len(scored)),
                        "mean_fitness": float(generation_mean),
                        "best_fitness": float(generation_best),
                        "parallel_batches": int(generation_parallel_batches),
                        "submit_wall_s": float(generation_submit_wall_s),
                        "future_wait_wall_s": float(generation_future_wait_wall_s),
                        "preview_eval_runs": int(generation_preview_eval_runs),
                        "preview_eval_wall_s": float(generation_preview_eval_wall_s),
                        "worker_error_count": int(worker_error_count - generation_worker_error_start),
                        "candidate_eval_wall_s_mean": float(np.mean(generation_candidate_eval_wall_s_values)) if generation_candidate_eval_wall_s_values else 0.0,
                        "candidate_eval_wall_s_p95": float(np.percentile(generation_candidate_eval_wall_s_values, 95.0)) if generation_candidate_eval_wall_s_values else 0.0,
                        "candidate_wall_per_sim_s_mean": float(np.mean(generation_candidate_wall_per_sim_s_values)) if generation_candidate_wall_per_sim_s_values else 0.0,
                        "candidate_controller_compute_ms_mean": float(np.mean(generation_candidate_controller_compute_ms_values)) if generation_candidate_controller_compute_ms_values else 0.0,
                    }
                )
                with self.state.lock:
                    self.state.optimization_generation_duration_history.append(float(generation_wall_s))
                    generation_duration_history = [
                        float(value)
                        for value in list(getattr(self.state, "optimization_generation_duration_history", []))
                    ]

                _emit_progress({
                    "generation": int(gen_idx),
                    "generations": int(generations),
                    "generation_duration_history": generation_duration_history,
                    "generation_mean": float(generation_mean),
                    "generation_best": float(generation_best),
                    "best_fitness": float(new_best),
                    "status": f"running generation {gen_idx}/{generations}",
                    "done": False,
                })

                # -- Convergence detection and early stopping ----------------
                # Convergence checks the most degenerate per-family covariance:
                # if ANY family is still ill-conditioned we keep evolving.
                convergence_cma_state = None
                if cma_states:
                    worst = None
                    for fam_state in cma_states.values():
                        cov = fam_state.get("cov") if isinstance(fam_state, dict) else None
                        if cov is None:
                            worst = fam_state
                            break
                        worst = fam_state if worst is None else worst
                    convergence_cma_state = worst
                if convergence_detector.update(gen_idx, generation_best, convergence_cma_state):
                    early_stopped = True
                    with self.state.lock:
                        self.state.optimization_status = (
                            f"early stop at generation {gen_idx}/{generations} "
                            f"(fitness stagnant for {convergence_detector.stagnant_streak} generations)"
                        )
                    _emit_progress({
                        "generation": int(gen_idx),
                        "generations": int(generations),
                        "generation_mean": float(generation_mean),
                        "generation_best": float(generation_best),
                        "best_fitness": float(new_best),
                        "status": f"early stop at generation {gen_idx}",
                        "done": True,
                        "early_stopped": True,
                    })
                    break

                elites = [dict(item["candidate"]) for item in scored[:elite_count]]
                if optimization_algorithm == "cmaes":
                    if evolve_sensor_family:
                        next_population = self._cmaes_next_generation_with_family_gene(
                            rng,
                            scored,
                            pop_size,
                            elite_count,
                            active_families,
                            sensor_groups,
                            scenarios,
                            young_range,
                            damping_range,
                            poisson_range,
                            material_cfg,
                            controller_cfg,
                            cma_states.setdefault(cma_state_key, {}),
                            noise_quality_cfg=noise_quality_cfg,
                        )
                    else:
                        # Partition scored candidates by family so each per-family
                        # CMA-ES only sees evidence from its own fingertip runs.
                        scored_by_family: dict[str, list] = {fam: [] for fam in active_families}
                        for item in scored:
                            cand_family = str(item.get("candidate", {}).get("family", "") or "")
                            if cand_family in scored_by_family:
                                scored_by_family[cand_family].append(item)
                        next_population = self._cmaes_next_generation_multi_family(
                            rng,
                            scored_by_family,
                            pop_size,
                            elite_count,
                            active_families,
                            sensor_groups,
                            scenarios,
                            young_range,
                            damping_range,
                            poisson_range,
                            material_cfg,
                            controller_cfg,
                            cma_states,
                            noise_quality_cfg=noise_quality_cfg,
                        )
                else:
                    if evolve_sensor_family:
                        next_population = [dict(c) for c in elites[:pop_size]]
                        while len(next_population) < int(pop_size):
                            parent = dict(rng.choice(elites))
                            child = self._mutate_candidate(
                                rng,
                                parent,
                                sensor_groups,
                                active_families,
                                scenarios,
                                young_range,
                                damping_range,
                                poisson_range,
                                material_cfg,
                                controller_cfg,
                                noise_quality_cfg=noise_quality_cfg,
                                evolve_family=True,
                            )
                            next_population.append(child)
                    else:
                        # Family-stratified GA: partition scored by family and
                        # breed each family's slice from its own elites so the
                        # genome never crosses fingertip-sensor boundaries.
                        scored_by_family_ga: dict[str, list] = {fam: [] for fam in active_families}
                        for item in scored:
                            cand_family = str(item.get("candidate", {}).get("family", "") or "")
                            if cand_family in scored_by_family_ga:
                                scored_by_family_ga[cand_family].append(item)
                        family_splits_next = split_population_across_families(pop_size, active_families)
                        elite_per_family = max(1, int(elite_count) // max(1, len(active_families)))
                        next_population = []
                        for fam, fam_pop in family_splits_next.items():
                            fam_scored = scored_by_family_ga.get(fam, [])
                            fam_elites = [dict(item["candidate"]) for item in fam_scored[:elite_per_family]] or [
                                self._random_candidate(
                                    rng, sensor_groups, [fam], scenarios,
                                    young_range, damping_range, poisson_range,
                                    material_cfg, controller_cfg,
                                    noise_quality_cfg=noise_quality_cfg,
                                )
                            ]
                            fam_pop_target = int(fam_pop)
                            fam_population = [dict(c) for c in fam_elites[:fam_pop_target]]
                            for parent_cand in fam_population:
                                parent_cand["family"] = fam
                            while len(fam_population) < fam_pop_target:
                                parent = dict(rng.choice(fam_elites))
                                parent["family"] = fam
                                child = self._mutate_candidate(
                                    rng,
                                    parent,
                                    sensor_groups,
                                    [fam],
                                    scenarios,
                                    young_range,
                                    damping_range,
                                    poisson_range,
                                    material_cfg,
                                    controller_cfg,
                                    noise_quality_cfg=noise_quality_cfg,
                                )
                                child["family"] = fam
                                fam_population.append(child)
                            next_population.extend(fam_population)
                population = next_population

            top_candidates = sorted(
                [item[2] for item in global_scored_heap],
                key=lambda r: float(r.get("fitness", float("-inf"))),
                reverse=True,
            )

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

            result_name = str(
                result_name_override
                if result_name_override is not None
                else getattr(self, "optimization_result_name", "")
            ).strip()
            run_wall_s = float(max(0.0, time.perf_counter() - run_wall_start_s))
            preview_overhead_pct = float(
                (100.0 * parallel_preview_eval_wall_s / run_wall_s)
                if run_wall_s > 1e-9
                else 0.0
            )
            submit_overhead_pct = float(
                (100.0 * parallel_submit_wall_s / run_wall_s)
                if run_wall_s > 1e-9
                else 0.0
            )
            future_wait_share_pct = float(
                (100.0 * parallel_future_wait_wall_s / run_wall_s)
                if run_wall_s > 1e-9
                else 0.0
            )
            fitness_config = {
                "tracking_weight": float(getattr(self, "optimization_fitness_tracking_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
                "overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
                "smoothness_weight": float(getattr(self, "optimization_fitness_smoothness_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
                "effort_weight": float(getattr(self, "optimization_fitness_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
                "cost_weight": float(getattr(self, "optimization_fitness_cost_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
                "warmup_skip_s": float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
            }
            fitness_weights = fitness_weights_from_config(fitness_config)
            with self.state.lock:
                batch_best_history_rows = list(getattr(self.state, "optimization_batch_best_history", []))
                generation_mean_history = [float(v) for v in list(getattr(self.state, "optimization_generation_history", []))]
                generation_best_history = [float(v) for v in list(getattr(self.state, "optimization_best_history", []))]
                per_family_best_history = {
                    str(fam): [float(v) for v in list(values)]
                    for fam, values in dict(getattr(self.state, "optimization_per_family_best_history", {}) or {}).items()
                }
                per_family_stats_snapshot = {
                    str(fam): to_jsonable(dict(stats))
                    for fam, stats in dict(getattr(self.state, "optimization_per_family_stats", {}) or {}).items()
                    if isinstance(stats, dict)
                }

            best_candidate_rows = enrich_candidate_rows(top_candidates, fitness_weights)
            per_family_best_candidate_rows = enrich_candidate_rows(
                [per_family_best_rows[family] for family in sorted(per_family_best_rows)],
                fitness_weights,
            )
            batch_best_candidate_rows = enrich_candidate_rows(batch_best_history_rows, fitness_weights)
            controller_ranges = {
                key: (
                    [int(controller_cfg[key][0]), int(controller_cfg[key][1])]
                    if key in CONTROLLER_INTEGER_GENES
                    else [float(controller_cfg[key][0]), float(controller_cfg[key][1])]
                )
                for key in CONTROLLER_NUMERIC_GENES
                if key in controller_cfg
            }
            controller_ranges["controller_input_filter_method"] = [
                str(ui_defaults.canonical_input_filter_method(v))
                for v in list(controller_cfg.get("controller_input_filter_method", []))
            ]
            scenario_selection = {
                "ids": [str(s) for s in list(scenarios)],
                "labels": [str(scenario_id_to_label(s)) for s in list(scenarios)],
            }
            search_space = {
                "sensor_groups": to_jsonable(sensor_groups),
                "sensor_families": [str(f) for f in list(families)],
                "sensor_family_evolution_mode": str(sensor_family_evolution_mode),
                "scenarios": [str(s) for s in list(scenarios)],
                "controller": {
                    "enabled": bool(controller_cfg.get("enabled", False)),
                    "optimized_genes": sorted(list(controller_cfg.get("opt_genes", set()))),
                    "types": [str(v) for v in list(controller_cfg.get("types", []))],
                    "ranges": to_jsonable(controller_ranges),
                    "fixed_values": to_jsonable(dict(controller_cfg.get("fixed", {}))),
                },
                "materials": {
                    "enabled": bool(material_cfg.get("enabled", True)),
                    "mode": str(material_cfg.get("mode", "continuous")),
                    "tip_body": str(material_cfg.get("tip_body", "tip_geom")),
                    "range_scope": str(material_cfg.get("range_scope", "general")),
                    "preset_scope": str(material_cfg.get("preset_scope", "general")),
                    "young_range": [float(young_range[0]), float(young_range[1])],
                    "damping_range": [float(damping_range[0]), float(damping_range[1])],
                    "poisson_range": [float(poisson_range[0]), float(poisson_range[1])],
                    "family_ranges": to_jsonable(dict(material_cfg.get("family_ranges", {}) or {})),
                    "presets": [str(v) for v in list(material_profiles)],
                    "family_presets": to_jsonable(dict(material_cfg.get("family_presets", {}) or {})),
                    "object_presets": [str(v) for v in list(object_material_presets)],
                    "fixed_profile": str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)),
                    "fixed_object_preset": str(material_cfg.get("fixed_object_preset", fixed_object_material_preset)),
                    "fixed_continuous": {
                        "young": float(material_cfg.get("fixed_young", ui_defaults.OPT_YOUNG_MIN)),
                        "damping": float(material_cfg.get("fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
                        "poisson": float(material_cfg.get("fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
                    },
                },
                "sensing": {
                    "noise_quality_coevolves": bool(noise_quality_cfg.get("coevolve", False)),
                    "noise_quality_presets": [str(v) for v in list(noise_quality_cfg.get("presets", []))],
                    "fixed_noise_quality_preset": str(noise_quality_cfg.get("fixed", "")),
                },
                "parameter_landscape": {
                    "evolved_numeric_bounds": {
                        str(key): [float(bounds[0]), float(bounds[1])]
                        for key, bounds in dict(evolution_spec.get("numeric_bounds", {}) or {}).items()
                    },
                    "evolved_categorical_values": {
                        str(key): to_jsonable(list(values or []))
                        for key, values in dict(evolution_spec.get("categorical_values", {}) or {}).items()
                    },
                },
            }
            evaluation_settings = {
                "xml_file": str(baseline.get("xml_file", "")),
                "active_profile": str(baseline.get("active_profile", "")),
                "target_force_n": float(baseline.get("target_force", ui_defaults.DEFAULT_TARGET_FORCE)),
                "eval_duration_s": float(total_budget_s),
                "eval_duration_mode": "scenario_end_time",
                "runtime_speed_scale": float(speed_scale),
                "use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
                "sensor_model_strict_mode": bool(getattr(self, "optimization_sensor_model_strict_mode", True)),
                "evaluation_backend": "process_pool_hidden" if worker_pool is not None else "single_runtime",
                "parallel_workers": int(parallel_workers),
                "grasped_object": {
                    "shape": str(baseline.get("grasped_object_shape", "")),
                    "size_preset": str(baseline.get("grasped_object_size_preset", "")),
                    "mass_kg": float(baseline.get("grasped_object_mass_kg", 0.0)),
                    "mesh": str(baseline.get("grasped_object_mesh", "")),
                    "material_preset": str(baseline.get("grasped_object_material_preset", "")),
                    "material_override_params": to_jsonable(dict(baseline.get("grasped_object_material_override_params", {}) or {})),
                },
                "scenario_runtime_tuning": to_jsonable(dict(baseline.get("scenario_runtime_tuning", {}) or {})),
            }
            fitness_component_summary = build_fitness_component_summary(best_candidate_rows, fitness_weights)
            comparison_row = build_comparison_row(
                best_candidate_row=best_candidate_rows[0] if best_candidate_rows else None,
                search_space=search_space,
                evaluation_settings=evaluation_settings,
                fitness_weights=fitness_weights,
                generation_count=len(generation_best_history),
                elapsed_seconds=run_wall_s,
            )
            payload = {
                "best_fitness": float(top_candidates[0].get("fitness", float("-inf"))) if top_candidates else float("-inf"),
                "best_genome": dict(top_candidates[0].get("candidate", {}) or {}) if top_candidates else {},
                "best_candidate": best_candidate_rows[0] if best_candidate_rows else {},
                "generation_count": int(len(generation_best_history)),
                "elapsed_seconds": float(run_wall_s),
                "scenarios": [str(s) for s in list(scenarios)],
                "scenario_details": build_scenario_details(scenarios),
                "scenario_selection": scenario_selection,
                "fitness_weights": fitness_weights,
                "fitness_component_summary": fitness_component_summary,
                "search_space": to_jsonable(search_space),
                "evaluation_settings": to_jsonable(evaluation_settings),
                "comparison_row": comparison_row,
                "result_analysis_notes": [
                    "Fitness is saved as a negative weighted penalty; higher values are better.",
                    "comparison_row is intentionally flat for CSV or Excel aggregation.",
                    "Optimizer-internal CMA-ES tuning parameters are omitted from analysis metadata.",
                ],
                "generation_mean_history": list(generation_mean_history),
                "generation_best_history": list(generation_best_history),
                "per_family_best_history": to_jsonable(per_family_best_history),
                "per_family_stats": to_jsonable(per_family_stats_snapshot),
                "run_config": {
                    "sensor_groups": sensor_groups,
                    "families": families,
                    "sensor_family_evolution_mode": str(sensor_family_evolution_mode),
                    "scenarios": scenarios,
                    "population_size": pop_size,
                    "parallel_workers": int(parallel_workers),
                    "evaluation_backend": "process_pool_hidden" if worker_pool is not None else "single_runtime",
                    "parallel_preview_enabled": bool(parallel_preview_enabled),
                    "parallel_preview_policy": "once_per_generation",
                    "generations": generations,
                    "eval_duration_s": float(sum(self._scenario_eval_budget_s(s) for s in scenarios)),
                    "eval_duration_mode": "scenario_end_time",
                    "mutation_std_ratio": float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)),
                    "elite_count": elite_count,
                    "algorithm": str(optimization_algorithm),
                    "seed": int(optimization_seed),
                    "use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
                    "fitness": dict(fitness_config),
                    "ranges": {
                        "young": [float(young_range[0]), float(young_range[1])],
                        "damping": [float(damping_range[0]), float(damping_range[1])],
                        "poisson": [float(poisson_range[0]), float(poisson_range[1])],
                        "material_range_scope": str(material_cfg.get("range_scope", "general")),
                        "family_material_ranges": dict(material_cfg.get("family_ranges", {}) or {}),
                        "material_preset_scope": str(material_cfg.get("preset_scope", "general")),
                        "family_material_presets": dict(material_cfg.get("family_presets", {}) or {}),
                    },
                    "material_coevolution": {
                        "enabled": bool(material_cfg.get("enabled", True)),
                        "mode": str(material_cfg.get("mode", "continuous")),
                        "tip_body": str(material_cfg.get("tip_body", "tip_geom")),
                        "range_scope": str(material_cfg.get("range_scope", "general")),
                        "preset_scope": str(material_cfg.get("preset_scope", "general")),
                        "family_ranges": dict(material_cfg.get("family_ranges", {}) or {}),
                        "presets": list(material_profiles),
                        "family_presets": dict(material_cfg.get("family_presets", {}) or {}),
                        "object_presets": list(object_material_presets),
                        "fixed_profile": str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)),
                        "fixed_object_preset": str(material_cfg.get("fixed_object_preset", fixed_object_material_preset)),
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
                        "ranges": to_jsonable(controller_ranges),
                        "fixed_values": dict(controller_cfg.get("fixed", {})),
                    },
                },
                "best_candidates": best_candidate_rows,
                "per_family_best_candidates": per_family_best_candidate_rows,
                "batch_best_candidates": batch_best_candidate_rows,
                "generation_mean_fitness": list(generation_mean_history),
                "generation_best_fitness": list(generation_best_history),
                "runtime_metrics": {
                    "schema_version": 1,
                    "run_wall_s": float(run_wall_s),
                    "worker_pool_init_wall_s": float(worker_pool_init_wall_s),
                    "parallel_batch_count": int(parallel_batch_count),
                    "parallel_submit_wall_s": float(parallel_submit_wall_s),
                    "parallel_future_wait_wall_s": float(parallel_future_wait_wall_s),
                    "parallel_preview_eval_runs": int(parallel_preview_eval_runs),
                    "parallel_preview_eval_wall_s": float(parallel_preview_eval_wall_s),
                    "parallel_preview_overhead_pct_of_run": float(preview_overhead_pct),
                    "parallel_submit_overhead_pct_of_run": float(submit_overhead_pct),
                    "parallel_future_wait_share_pct_of_run": float(future_wait_share_pct),
                    "evaluated_candidate_count": int(total_evaluated_count),
                    "worker_error_count": int(worker_error_count),
                    "worker_error_ratio": float(
                        float(worker_error_count) / float(max(1, total_evaluated_count))
                    ),
                    "candidate_eval_wall_s_mean": float(np.mean(candidate_eval_wall_s_values)) if candidate_eval_wall_s_values else 0.0,
                    "candidate_eval_wall_s_p95": float(np.percentile(candidate_eval_wall_s_values, 95.0)) if candidate_eval_wall_s_values else 0.0,
                    "candidate_wall_per_sim_s_mean": float(np.mean(candidate_wall_per_sim_s_values)) if candidate_wall_per_sim_s_values else 0.0,
                    "candidate_controller_compute_ms_mean": float(np.mean(candidate_controller_compute_ms_values)) if candidate_controller_compute_ms_values else 0.0,
                    "generation_metrics": [
                        dict(entry)
                        for entry in list(generation_runtime_metrics)
                    ],
                },
            }
            if isinstance(grid_metadata, dict):
                payload["fitness_grid"] = to_jsonable(dict(grid_metadata))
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

        except (RuntimeError, ValueError, TypeError, OSError, KeyError) as exc:
            failed_exc = exc
            log_event(logger, logging.WARNING, "optimization_run_failed", "Optimization run failed", error=str(exc))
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
            self._optimization_stop_event = None
            if worker_stop_event is not None:
                worker_stop_event.set()
            if worker_pool is not None:
                try:
                    worker_pool.shutdown(wait=True, cancel_futures=True)
                except (RuntimeError, OSError):
                    log_event(logger, logging.DEBUG, "worker_pool_shutdown_failed", "Worker pool shutdown failed")

            # Whether the user stopped the run or it completed naturally,
            # apply the best-found candidate to the runtime so the manual
            # tab reflects it and can be tweaked further. Fall back to the
            # baseline restore only when no candidate is available.
            stopped_by_user = False
            best_candidate_to_apply = None
            best_fitness_to_apply = float("-inf")
            best_source = "none"
            with self.state.lock:
                stopped_by_user = bool(getattr(self.state, "optimization_stop_requested", False))

            with self.state.lock:
                ranked_candidates = list(getattr(self.state, "optimization_best_candidates", []) or [])
            selected_best = self._select_best_candidate_for_runtime_apply(
                ranked_candidates,
                global_best_row,
                global_scored_heap,
            )
            if bool(apply_best_on_finish) and isinstance(selected_best, dict):
                best_candidate_to_apply = dict(selected_best.get("candidate", {}) or {})
                best_fitness_to_apply = float(selected_best.get("fitness", float("-inf")))
                best_source = str(selected_best.get("source", "none") or "none")

            if best_candidate_to_apply:
                self._apply_candidate_to_runtime(
                    best_candidate_to_apply,
                    baseline["sensor_model_overrides"],
                    # use_ui_reset=False: this runs on the worker thread; _request_full_env_reset
                    # calls DPG directly and will SIGSEGV if the context is already destroyed
                    # on shutdown. The UI render cycle picks up the state change on the next frame.
                    use_ui_reset=False,
                )
                with self.state.lock:
                    self.state.optimization_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
                    self.state.optimization_running = False
                    self.state.optimization_stop_requested = False
                    self.state.optimization_preview_done = False
                    best_fitness = float(best_fitness_to_apply)
                    end_reason = "stopped by user" if stopped_by_user else "completed"
                    self.state.optimization_status = (
                        f"{end_reason} | best={best_fitness:.4f} applied"
                    )
                log_event(
                    logger,
                    logging.INFO,
                    "optimization_applied_best_candidate",
                    "Applied best optimization candidate to runtime",
                    source=best_source,
                    fitness=float(best_fitness_to_apply),
                )
                # Do NOT call _sync_ui_from_state() here: this runs on the worker thread,
                # and the DPG context may already be destroyed on app shutdown (SIGSEGV).
                # State changes are picked up by the UI render cycle on the next frame.
            else:
                with self.state.lock:
                    self.state.sensor_model_overrides = dict(baseline["sensor_model_overrides"])
                    self.state.scenario_id = str(baseline["scenario_id"])
                    self.state.scenario_runtime_tuning = {
                        str(k): dict(v)
                        for k, v in dict(baseline.get("scenario_runtime_tuning", {}) or {}).items()
                        if isinstance(k, str) and isinstance(v, dict)
                    }
                    self.state.scenario_end_time_s = float(
                        baseline.get(
                            "scenario_end_time_s",
                            getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0),
                        )
                    )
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
                    self.state.pre_contact_velocity_scale = float(baseline["pre_contact_velocity_scale"])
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
                    self.state.optimization_preview_done = False

                self._request_worker_reset()

            # Clear optimization caches after shutdown.
            try:
                from robot_grasp.config.xml.builder import clear_xml_cache
                from robot_grasp.simulator.pinch_task import clear_model_cache
                clear_xml_cache()
                clear_model_cache()
            except (ImportError, RuntimeError):
                log_event(logger, logging.DEBUG, "cache_clear_failed", "Failed to clear optimization caches")

        if failed_exc is not None and bool(raise_on_failure):
            raise failed_exc

    def _run_optimization_grid_worker(self):
        """Run in-process optimization once for each fitness-grid configuration."""

        original_result_name = str(getattr(self, "optimization_result_name", "") or "").strip()
        folder_name = original_result_name[:-5] if original_result_name.lower().endswith(".json") else original_result_name
        original_values = {
            component.weight_field: float(getattr(self, component.weight_field, component.default_value))
            for component in FITNESS_GRID_COMPONENTS
        }
        original_sample_counts = {
            component.sample_count_field: coerce_fitness_grid_sample_count(getattr(self, component.sample_count_field, 1))
            for component in FITNESS_GRID_COMPONENTS
        }
        with self.state.lock:
            baseline_overrides = {
                str(k): dict(v)
                for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }

        grid_payload = dict(self._optimization_preferences_payload())
        grid_entries = build_fitness_grid(grid_payload)
        if not grid_entries:
            with self.state.lock:
                self.state.optimization_running = False
                self.state.optimization_status = "grid failed: no fitness configurations"
            return

        self._optimization_grid_stop_requested = False
        total_runs = int(len(grid_entries))
        completed_runs = 0
        all_best_rows: list[dict] = []
        global_best_row: dict | None = None

        try:
            for run_index, entry in enumerate(grid_entries, start=1):
                if bool(getattr(self, "_optimization_grid_stop_requested", False)):
                    break
                with self.state.lock:
                    if bool(getattr(self.state, "optimization_stop_requested", False)):
                        break

                for field_name, value in entry.items():
                    setattr(self, field_name, float(value))
                result_name = fitness_grid_result_name(folder_name, entry)
                status_label = fitness_grid_status_label(entry)
                grid_metadata = {
                    "enabled": True,
                    "run_index": int(run_index),
                    "run_total": int(total_runs),
                    "result_folder": str(folder_name or "fitness_grid"),
                    "fitness_weights": dict(entry),
                    "status_label": str(status_label),
                }

                def _grid_progress(payload, *, _run_index=run_index, _total_runs=total_runs, _status_label=status_label):
                    status = str(dict(payload or {}).get("status", "") or "")
                    with self.state.lock:
                        if not status:
                            status = str(getattr(self.state, "optimization_status", "") or "")
                        self.state.optimization_status = f"grid {_run_index}/{_total_runs} | {status} | {_status_label}"

                self._run_optimization_worker(
                    progress_callback=_grid_progress,
                    raise_on_failure=False,
                    result_name_override=result_name,
                    apply_best_on_finish=False,
                    grid_metadata=grid_metadata,
                )
                completed_runs += 1

                with self.state.lock:
                    ranked_rows = list(getattr(self.state, "optimization_best_candidates", []) or [])
                for row in ranked_rows:
                    if not isinstance(row, dict):
                        continue
                    copied = {
                        "candidate": dict(row.get("candidate", {}) or {}),
                        "fitness": float(row.get("fitness", float("-inf"))),
                        "metrics": dict(row.get("metrics", {}) or {}),
                        "generation": int(row.get("generation", 0) or 0),
                        "fitness_grid": dict(grid_metadata),
                    }
                    all_best_rows.append(copied)
                    if global_best_row is None or float(copied["fitness"]) > float(global_best_row.get("fitness", float("-inf"))):
                        global_best_row = dict(copied)
        finally:
            for field_name, value in original_values.items():
                setattr(self, field_name, float(value))
            for field_name, value in original_sample_counts.items():
                setattr(self, field_name, int(value))
            self.optimization_result_name = original_result_name
            self._save_optimization_preferences()

        top_limit = int(getattr(ui_defaults, "OPTIMIZATION_RESULT_TOP_K", 10))
        all_best_rows = sorted(all_best_rows, key=lambda row: float(row.get("fitness", float("-inf"))), reverse=True)[:top_limit]
        stopped = bool(getattr(self, "_optimization_grid_stop_requested", False))
        best_candidate = dict(global_best_row.get("candidate", {}) or {}) if isinstance(global_best_row, dict) else {}
        if best_candidate:
            self._apply_candidate_to_runtime(best_candidate, baseline_overrides, use_ui_reset=False)

        with self.state.lock:
            self.state.optimization_best_candidates = list(all_best_rows)
            self.state.optimization_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
            self.state.optimization_running = False
            self.state.optimization_stop_requested = False
            self.state.optimization_preview_done = False
            if best_candidate and isinstance(global_best_row, dict):
                best_fitness = float(global_best_row.get("fitness", float("-inf")))
                outcome = "stopped" if stopped else "finished"
                self.state.optimization_status = f"grid {outcome} {completed_runs}/{total_runs} | best={best_fitness:.4f} applied"
            elif stopped:
                self.state.optimization_status = f"grid stopped {completed_runs}/{total_runs} | no candidates"
            else:
                self.state.optimization_status = f"grid finished {completed_runs}/{total_runs} | no candidates"
        self._optimization_grid_stop_requested = False

    def _stop_optimization(self, sender=None, app_data=None, user_data=None):
        self._optimization_grid_stop_requested = True
        headless_active = False
        primary = getattr(self, "optimization_headless_process", None)
        if primary is not None and primary.poll() is None:
            headless_active = True
        if not headless_active:
            for p in list(getattr(self, "optimization_headless_processes", []) or []):
                if p is not None and p.poll() is None:
                    headless_active = True
                    break

        stop_event = getattr(self, "_optimization_stop_event", None)
        if stop_event is not None:
            try:
                stop_event.set()
            except (RuntimeError, AttributeError):
                log_event(logger, logging.DEBUG, "stop_event_set_failed", "Failed to set optimization stop event")

        if headless_active:
            self._terminate_headless_optimizations(wait_s=1.0, status_text="headless stopped by user")

        with self.state.lock:
            self.state.optimization_stop_requested = True
            self.state.optimization_preview_done = False
            if headless_active:
                self.state.optimization_status = "headless stopped by user"
            else:
                self.state.optimization_status = "stopping — applying best solution"
            self.state.optimization_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)

    def _reset_optimization_profile_defaults(self, sender=None, app_data=None, user_data=None):
        self.optimization_sensor_groups_text = ""
        self.optimization_link_selected_tips = bool(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))
        self.optimization_sensor_families_text = "ideal, N1"
        self.optimization_sensor_family_evolution_mode = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE", "separate_population"))
        self.optimization_scenarios_text = ""
        self.optimization_pop_size = int(ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)
        self.optimization_parallel_workers = int(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1))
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
        self.optimization_material_range_scope = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_RANGE_SCOPE", "general"))
        self.optimization_material_family_ranges_json = "{}"
        self.optimization_material_backend_body_type = str(sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        self.optimization_material_presets_text = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch"))
        self.optimization_material_preset_scope = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESET_SCOPE", "general"))
        self.optimization_material_family_presets_json = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_FAMILY_PRESETS_JSON", "{}"))
        self.optimization_noise_quality_presets_text = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT", "low, medium, high"))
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
            "mpc_q,mpc_r,mpc_lf,mpc_ld,mpc_horizon,pre_contact_velocity_scale,"
            "controller_sampling_rate_hz,controller_input_filter_alpha,"
            "controller_input_filter_method,controller_input_filter_beta,controller_input_filter_gamma"
        )
        self.optimization_use_current_values_for_fixed = True
        self.optimization_controller_types_text = str(ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)
        self.optimization_input_filter_methods_text = ", ".join(
            [
                str(ui_defaults.canonical_input_filter_method(v))
                for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf")))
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
        self.optimization_pre_contact_velocity_scale_min = float(ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN)
        self.optimization_pre_contact_velocity_scale_max = float(ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX)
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
        self.optimization_algorithm = str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga"))
        self.optimization_cma_step_scale = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))
        self.optimization_cma_mean_lr = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))
        self.optimization_cma_cov_lr = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))
        self.optimization_cma_elite_frac = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))
        self.optimization_cma_cov_reg = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))
        self.optimization_cma_category_mutation_prob = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))
        self.optimization_fitness_tracking_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))
        self.optimization_fitness_overshoot_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))
        self.optimization_fitness_smoothness_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))
        self.optimization_fitness_effort_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))
        self.optimization_fitness_cost_weight = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))
        self.optimization_fitness_grid_enabled = False
        self.optimization_fitness_tracking_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))
        self.optimization_fitness_tracking_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))
        self.optimization_fitness_tracking_samples = 1
        self.optimization_fitness_overshoot_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))
        self.optimization_fitness_overshoot_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))
        self.optimization_fitness_overshoot_samples = 1
        self.optimization_fitness_smoothness_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))
        self.optimization_fitness_smoothness_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))
        self.optimization_fitness_smoothness_samples = 1
        self.optimization_fitness_effort_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))
        self.optimization_fitness_effort_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))
        self.optimization_fitness_effort_samples = 1
        self.optimization_fitness_cost_min = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))
        self.optimization_fitness_cost_max = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))
        self.optimization_fitness_cost_samples = 1
        self.optimization_fitness_warmup_skip_s = float(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))
        self.optimization_current_run_params = {}

        self._save_optimization_preferences()
        if hasattr(self, "_sync_optimization_sensor_family_mode_ui"):
            self._sync_optimization_sensor_family_mode_ui()
        if hasattr(self, "_sync_ui_from_state"):
            self._sync_ui_from_state()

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
            profile = str(cfg.get("tip_material_profile", "-") or "-")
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

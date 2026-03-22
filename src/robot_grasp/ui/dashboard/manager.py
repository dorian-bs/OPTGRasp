from .mixins.camera import UICameraMixin
from .mixins.controls import UIControlsMixin
from .mixins.layout import UILayoutMixin
from .mixins.optimization import UIOptimizationMixin
from .mixins.persistence import UIPersistenceMixin
from .mixins.plotting import UIPlottingMixin
from .mixins.runtime import UIRuntimeMixin
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class UIManager(
    UIPlottingMixin,
    UIOptimizationMixin,
    UIControlsMixin,
    UIPersistenceMixin,
    UICameraMixin,
    UILayoutMixin,
    UIRuntimeMixin,
):
    def __init__(self, state, available_xmls):
        self.state = state
        self.available_xmls = available_xmls
        self.tex_tag = "mujoco_render_texture"
        self.camera_image_tag = "ui_camera_image"
        self.camera_panel_tag = "ui_camera_panel"
        self.camera_handlers_tag = "ui_camera_handlers"
        self._camera_drag_active = False
        self._camera_last_mouse_pos = None
        self.dynamic_torque_tags = {}
        self.dynamic_torque_checks = {}
        self.dynamic_adc_tags = {}
        self.dynamic_adc_noisy_tags = {}
        self.dynamic_opt_numeric_tags = {}
        self.dynamic_opt_categorical_tags = {}
        self.dynamic_opt_evolution_curve_checks = {}
        self.dynamic_adc_curve_checks = {}
        self.dynamic_torque_curve_checks = {}
        self.plot_curve_labels = {}
        self.torque_channel_visibility = {}
        self.torque_selector_group_tag = "ui_torque_selector_group"
        self.camera_panel_height_regular = 500
        self.camera_image_size_regular = 400
        self.dashboard_window_tag = "ui_dashboard_window"
        self.left_panel_tag = "ui_left_panel"
        self.right_panel_tag = "ui_right_panel"
        self.plot_slot_container_tags = [
            "ui_plot_slot_1",
            "ui_plot_slot_2",
            "ui_plot_slot_3",
            "ui_plot_slot_4",
        ]
        self.plot_slot_selector_tags = {
            "slot_1": "ui_plot_slot_select_1",
            "slot_2": "ui_plot_slot_select_2",
            "slot_3": "ui_plot_slot_select_3",
            "slot_4": "ui_plot_slot_select_4",
        }
        self._responsive_layout_sig = None
        self._last_plotted_t = None
        self.xml_control_group_tag = "ui_xml_control_group"
        self.xml_secondary_control_tags = {}
        self._position_target_bounds = (-1.0, 1.0)
        self.sensor_control_group_tag = "ui_sensor_control_group"
        self.sensor_empty_text_tag = "ui_sensor_control_empty"
        self.sensor_row_tags = {}
        self.sensor_model_combo_tags = {}
        self.sensor_tip_profile_combo_tags = {}
        self.sensor_tip_body_combo_tags = {}
        self.sensor_tip_young_tags = {}
        self.sensor_tip_damping_tags = {}
        self.sensor_tip_poisson_tags = {}
        self.previous_run_snapshot = None
        self.show_previous_run_overlay = False
        self.pin_previous_run_mode = False
        self.pin_previous_run_button_tag = "ui_btn_pin_previous_run"
        self.optimization_sensor_groups_text = ""
        self.optimization_link_selected_tips = bool(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))
        self.optimization_sensor_families_text = "ideal, N1"
        self.optimization_scenarios_text = ""
        self.optimization_sensor_group_checkbox_tags = {}
        self.optimization_sensor_family_checkbox_tags = {}
        self.optimization_scenario_checkbox_tags = {}
        self.optimization_material_preset_checkbox_tags = {}
        self.optimization_object_material_preset_checkbox_tags = {}
        self.optimization_controller_type_checkbox_tags = {}
        self.optimization_controller_gene_checkbox_tags = {}
        self.optimization_controller_gene_run_checkbox_tags = {}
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
        self.optimization_material_fixed_family = "balanced"
        self.optimization_material_fixed_young = float(ui_defaults.OPT_YOUNG_MIN)
        self.optimization_material_fixed_damping = float(ui_defaults.OPT_DAMPING_MIN)
        self.optimization_material_fixed_poisson = float(ui_defaults.OPT_POISSON_MIN)
        self.optimization_coevolve_controller = bool(ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)
        self.optimization_controller_genes_text = "controller_type,pid_kp,pid_ki,pid_kd,mpc_q,mpc_r,mpc_lf,mpc_ld,mpc_horizon,controller_sampling_rate_hz,controller_input_filter_alpha,controller_input_filter_method,controller_input_filter_beta,controller_input_filter_gamma"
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
        self.optimization_run_headless = False
        self.optimization_evolution_use_moving_average = False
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
        self.optimization_result_name = ""
        self.optimization_selected_saved_result = ""
        self.optimization_selected_best_candidate = ""
        self.optimization_best_candidate_map = {}
        self.optimization_worker_thread = None

        opt_prefs = dict(getattr(self.state, "optimization_preferences", {}) or {})

        def _apply_opt_pref(attr_name, cast_fn):
            if attr_name not in opt_prefs:
                return
            try:
                setattr(self, attr_name, cast_fn(opt_prefs[attr_name]))
            except (TypeError, ValueError):
                return

        str_attrs = [
            "optimization_sensor_groups_text",
            "optimization_sensor_families_text",
            "optimization_scenarios_text",
            "optimization_controller_genes_text",
            "optimization_controller_types_text",
            "optimization_input_filter_methods_text",
            "optimization_result_name",
            "optimization_material_presets_text",
            "optimization_object_material_presets_text",
            "optimization_algorithm",
        ]
        bool_attrs = [
            "optimization_link_selected_tips",
            "optimization_coevolve_material",
            "optimization_coevolve_controller",
            "optimization_use_current_values_for_fixed",
            "optimization_run_headless",
            "optimization_evolution_use_moving_average",
            "optimization_sensor_model_strict_mode",
            "optimization_use_noisy_measurement",
        ]
        int_attrs = [
            "optimization_pop_size",
            "optimization_generations",
            "optimization_elite_count",
            "optimization_mpc_horizon_min",
            "optimization_mpc_horizon_max",
        ]
        float_attrs = [
            "optimization_eval_duration_s",
            "optimization_mutation_std_ratio",
            "optimization_young_min",
            "optimization_young_max",
            "optimization_damping_min",
            "optimization_damping_max",
            "optimization_poisson_min",
            "optimization_poisson_max",
            "optimization_pid_kp_min",
            "optimization_pid_kp_max",
            "optimization_pid_ki_min",
            "optimization_pid_ki_max",
            "optimization_pid_kd_min",
            "optimization_pid_kd_max",
            "optimization_mpc_q_min",
            "optimization_mpc_q_max",
            "optimization_mpc_r_min",
            "optimization_mpc_r_max",
            "optimization_mpc_lf_min",
            "optimization_mpc_lf_max",
            "optimization_mpc_ld_min",
            "optimization_mpc_ld_max",
            "optimization_ctrl_rate_min_hz",
            "optimization_ctrl_rate_max_hz",
            "optimization_input_alpha_min",
            "optimization_input_alpha_max",
            "optimization_input_beta_min",
            "optimization_input_beta_max",
            "optimization_input_gamma_min",
            "optimization_input_gamma_max",
            "optimization_runtime_speed_scale",
            "optimization_material_fixed_young",
            "optimization_material_fixed_damping",
            "optimization_material_fixed_poisson",
            "optimization_cma_step_scale",
            "optimization_cma_mean_lr",
            "optimization_cma_cov_lr",
            "optimization_cma_elite_frac",
            "optimization_cma_cov_reg",
            "optimization_cma_category_mutation_prob",
            "optimization_fitness_error_weight",
            "optimization_fitness_ideal_input_similarity_weight",
            "optimization_fitness_overshoot_weight",
            "optimization_fitness_stability_weight",
            "optimization_fitness_command_effort_weight",
            "optimization_fitness_warmup_ratio",
            "optimization_fitness_warmup_cap_s",
        ]

        str_attrs.extend([
            "optimization_material_mode",
            "optimization_material_backend_body_type",
            "optimization_material_fixed_family",
        ])

        for attr_name in str_attrs:
            _apply_opt_pref(attr_name, lambda v: str(v or ""))
        for attr_name in bool_attrs:
            _apply_opt_pref(attr_name, bool)
        for attr_name in int_attrs:
            _apply_opt_pref(attr_name, int)
        for attr_name in float_attrs:
            _apply_opt_pref(attr_name, float)

        # Backward-compatibility migration: older saved optimization preferences
        # may omit newer controller filter genes, which prevents their evolution
        # traces from being recorded and shown in the evolution graph.
        selected_genes = set(self._selected_gene_set(getattr(self, "optimization_controller_genes_text", "")))
        if selected_genes:
            for gene in (
                "controller_input_filter_method",
                "controller_input_filter_beta",
                "controller_input_filter_gamma",
            ):
                selected_genes.add(gene)
            self.optimization_controller_genes_text = ",".join(
                [gene for gene in self._CONTROLLER_GENE_ORDER if gene in selected_genes]
            )

        with self.state.lock:
            self._startup_controller_profile = str(getattr(self.state, "active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME) or ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME)
            startup_controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
        self._startup_controller_snapshot = self._capture_manual_control_snapshot()
        self._startup_controller_snapshot["controller_type"] = startup_controller_type

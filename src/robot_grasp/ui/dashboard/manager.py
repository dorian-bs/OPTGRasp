"""Runtime module for robot_grasp.ui.dashboard.manager.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.ui.dashboard.interaction.camera.UICameraMixin`
    - `robot_grasp.ui.dashboard.interaction.controls.UIControlsMixin`
    - `robot_grasp.ui.dashboard.interaction.layout.UILayoutMixin`
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

from .interaction.camera import UICameraMixin
from .interaction.controls import UIControlsMixin
from .interaction.layout import UILayoutMixin
from .analysis.optimization import UIOptimizationMixin
from .analysis.persistence import UIPersistenceMixin
from .analysis.plotting import UIPlottingMixin
from .interaction.runtime import UIRuntimeMixin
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
    """Implement UIManager behavior."""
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
        self.dynamic_opt_star_tags = {}
        self.dynamic_opt_evolution_curve_checks = {}
        self.dynamic_opt_star_curve_checks = {}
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
        self._plot_last_refresh_wall_s = 0.0
        self._plot_last_sample_seq = -1
        self._debug_panel_text_cache = {}
        self._debug_panel_last_refresh_wall_s = 0.0
        self._debug_panel_last_refresh_hz = float(getattr(ui_defaults, "DEBUG_PANEL_REFRESH_VISIBLE_HZ", 4.0))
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
        opt_defaults = dict(ui_defaults.optimization_preferences_defaults())

        def _cast_like(default_value, raw_value):
            if isinstance(default_value, bool):
                return bool(raw_value)
            if isinstance(default_value, int) and not isinstance(default_value, bool):
                try:
                    return int(raw_value)
                except (TypeError, ValueError):
                    return int(default_value)
            if isinstance(default_value, float):
                try:
                    return float(raw_value)
                except (TypeError, ValueError):
                    return float(default_value)
            return str(raw_value or "")

        for field_name, default_value in opt_defaults.items():
            setattr(self, field_name, _cast_like(default_value, default_value))

        self.optimization_current_run_params = {}
        self.optimization_selected_saved_result = ""
        self.optimization_selected_best_candidate = ""
        self.optimization_best_candidate_map = {}
        self.optimization_worker_thread = None

        opt_prefs = dict(getattr(self.state, "optimization_preferences", {}) or {})

        for field_name, default_value in opt_defaults.items():
            if field_name not in opt_prefs:
                continue
            setattr(self, field_name, _cast_like(default_value, opt_prefs[field_name]))

        # Backward-compatibility migration: older saved optimization preferences
        # may omit newer controller filter genes, which prevents their evolution
        # traces from being recorded and shown in the evolution graph.
        selected_genes = set(self._selected_gene_set(getattr(self, "optimization_controller_genes_text", "")))
        if selected_genes:
            for gene in (
                "pre_contact_velocity_scale",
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

from .mixins.camera import UICameraMixin
from .mixins.controls import UIControlsMixin
from .mixins.layout import UILayoutMixin
from .mixins.persistence import UIPersistenceMixin
from .mixins.plotting import UIPlottingMixin
from .mixins.runtime import UIRuntimeMixin
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class UIManager(
    UIPlottingMixin,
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
        with self.state.lock:
            self._startup_controller_profile = str(getattr(self.state, "active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME) or ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME)
            startup_controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
        self._startup_controller_snapshot = self._capture_manual_control_snapshot()
        self._startup_controller_snapshot["controller_type"] = startup_controller_type

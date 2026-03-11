import dearpygui.dearpygui as dpg
import numpy as np

from robot_grasp.robotics.robots.profiles import default_controller_profile_for_xml
from robot_grasp.config.scenarios import default_camera_for_xml, default_scenario_for_xml, scenario_id_to_label


class UILifecycleMixin:
    def _apply_default_camera_config(self, camera_cfg):
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_azimuth = float(camera_cfg.get("azimuth", self.state.camera_azimuth))
            self.state.camera_elevation = float(camera_cfg.get("elevation", self.state.camera_elevation))
            self.state.camera_distance = float(camera_cfg.get("distance", self.state.camera_distance))
            lookat = camera_cfg.get("lookat", None)
            if isinstance(lookat, (list, tuple)) and len(lookat) >= 3:
                self.state.camera_lookat_x = float(lookat[0])
                self.state.camera_lookat_y = float(lookat[1])
                self.state.camera_lookat_z = float(lookat[2])
            else:
                lookat_z = camera_cfg.get("lookat_z", camera_cfg.get("height", None))
                if lookat_z is not None:
                    self.state.camera_lookat_z = float(lookat_z)

    def _load_linked_profile_for_xml(self, selected_xml):
        linked_profile = default_controller_profile_for_xml(selected_xml)
        if not linked_profile:
            return
        saved = self.state.get_saved_configs()
        if linked_profile in saved:
            self._load_controller(None, linked_profile)
            if dpg.does_item_exist("ui_config_combo"):
                dpg.set_value("ui_config_combo", linked_profile)

    def _handle_xml_file_change(self, selected_xml):
        self.state.set_last_used_xml(selected_xml)
        self._refresh_xml_control_schema(selected_xml, reset_values=True)
        self._sync_sensor_config_controls(selected_xml, reset_values=True)
        self._update_pid_slider_bounds(selected_xml)

        default_scenario = default_scenario_for_xml(selected_xml)
        camera_cfg = default_camera_for_xml(selected_xml)
        with self.state.lock:
            self.state.preserve_camera_on_reset = False
            self.state.scenario_id = default_scenario
        self._apply_default_camera_config(camera_cfg)

        if dpg.does_item_exist("ui_scenario_combo"):
            dpg.set_value("ui_scenario_combo", scenario_id_to_label(default_scenario))
        self._sync_camera_controls()
        self._load_linked_profile_for_xml(selected_xml)
        self._trigger_reset()

    def _request_sim_reset(self, preserve_camera=True):
        with self.state.lock:
            self.state.preserve_camera_on_reset = bool(preserve_camera)
            self.state.reset_flag = True

    def _clear_runtime_traces(self, capture_previous_run=False):
        if capture_previous_run:
            self._capture_previous_run_snapshot()

        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "torque_data", {}).values():
                deque_buf.clear()
            self.state.debug_info = {}
            self.state.mode = "run"

        self._clear_plot_series()

    def _request_full_env_reset(self, preserve_camera=True):
        self._clear_runtime_traces(capture_previous_run=True)
        self._request_sim_reset(preserve_camera=preserve_camera)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.set_item_label("ui_btn_pause", "Pause Sim")

"""Environment/bootstrap mixin for the UI physics runtime."""

import collections

import numpy as np
import mujoco

from robot_grasp.config.xml.builder import build_active_xml
from robot_grasp.config.simulation.pinch_task import PinchTaskEnv
from robot_grasp.config.scenarios import (
    default_camera_for_xml,
    infer_gripper_force_sign,
    infer_sensor_force_signs,
)
from robot_grasp.ui.runtime.physics.sensor_config import build_active_sensor_config, xml_has_include
from robot_grasp.ui.runtime.shared import defaults as ui_defaults


class PhysicsThreadEnvMixin:
    @staticmethod
    def _xml_has_include(xml_path):
        return xml_has_include(xml_path)

    def _build_active_sensor_config(self, xml_rel_path, xml_path):
        available_sensors = self._available_sensor_names_from_xml(xml_path)
        has_include, sensor_layout, active_config, active_sensor_names, saturation_limits_enabled = build_active_sensor_config(
            state=self.state,
            test_config=self.test_config,
            xml_rel_path=xml_rel_path,
            xml_path=xml_path,
            available_sensors=set(available_sensors),
            tactile_tokens=self._plugin_tactile_tokens(),
        )
        self.sensor_layout = sensor_layout
        self.active_sensor_names = list(active_sensor_names)
        return has_include, active_config, saturation_limits_enabled

    def _apply_sensor_state_buffers(self, active_config):
        tactile_tokens = self._plugin_tactile_tokens()
        tactile_channels = sorted([
            s for s in self.active_sensor_names
            if any(tok in str(s).lower() for tok in tactile_tokens)
        ])
        torque_channels = sorted([
            s for s in self.active_sensor_names
            if s in set(self.sensor_layout.torque_channels)
        ])
        history_maxlen = self.state.plot_data["time"].maxlen if "time" in self.state.plot_data else None
        adc_bounds = self._sensor_measurement_bounds(active_config)
        force_bounds = self._sensor_force_bounds(active_config)

        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()

            self.state.tactile_channels = tactile_channels
            if history_maxlen is None:
                self.state.tactile_data = {k: collections.deque(maxlen=None) for k in tactile_channels}
                self.state.tactile_force_data = {k: collections.deque(maxlen=None) for k in tactile_channels}
            else:
                self.state.tactile_data = {
                    k: collections.deque([0.0] * history_maxlen, maxlen=history_maxlen)
                    for k in tactile_channels
                }
                self.state.tactile_force_data = {
                    k: collections.deque([0.0] * history_maxlen, maxlen=history_maxlen)
                    for k in tactile_channels
                }

            self.state.torque_channels = torque_channels
            if history_maxlen is None:
                self.state.torque_data = {k: collections.deque(maxlen=None) for k in torque_channels}
            else:
                self.state.torque_data = {
                    k: collections.deque([0.0] * history_maxlen, maxlen=history_maxlen)
                    for k in torque_channels
                }
            if adc_bounds is not None:
                self.state.adc_y_min, self.state.adc_y_max = adc_bounds
            if force_bounds is not None:
                self.state.force_y_min, self.state.force_y_max = force_bounds
            self.state.debug_info = {}

    def _create_env_instance(self, has_include, active_config, xml_path, gravity_scale=ui_defaults.DEFAULT_GRAVITY_SCALE, sensor_saturation_limits_enabled=ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED):
        xml_string = build_active_xml(
            xml_path,
            self.active_sensor_names,
            gravity_scale=gravity_scale,
            fingertip_solref="0.015 1",
            fingertip_solimp="0.95 0.99 0.001 0.5 2"
        )
        if has_include:
            self.env = PinchTaskEnv(
                xml_string,
                active_config,
                xml_path=xml_path,
                sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
                load_from_path=True,
            )
        else:
            self.env = PinchTaskEnv(
                xml_string,
                active_config,
                xml_path=xml_path,
                sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
            )

    def _refresh_sensor_signs(self, xml_rel_path):
        self.gripper_force_sign = float(infer_gripper_force_sign(xml_rel_path))
        with self.state.lock:
            sign_mode = str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK).strip().lower()

        if sign_mode == "normalized":
            self.sensor_force_signs = infer_sensor_force_signs(
                xml_rel_path,
                self.active_sensor_names,
                default_sign=1.0,
            )
            self.tactile_force_sign = float(self.sensor_force_signs.get("__tactile__", 1.0))
        else:
            self.sensor_force_signs = {}
            self.tactile_force_sign = 1.0

    def _init_renderer(self, render_w, render_h):
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None

        try:
            self.renderer = mujoco.Renderer(self.env.model, height=render_h, width=render_w)
            self.free_camera = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(self.free_camera)
        except (RuntimeError, TypeError, ValueError) as e:
            print("Could not initialize renderer:", e)

    def _apply_default_camera_if_needed(self, xml_rel_path, preserve_camera_on_reset):
        keep_current_camera = (
            preserve_camera_on_reset
            and self._last_xml_rel_path is not None
            and str(self._last_xml_rel_path) == str(xml_rel_path)
        )
        if keep_current_camera:
            return

        camera_cfg = default_camera_for_xml(xml_rel_path)
        if not camera_cfg:
            return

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

    def _post_env_reset_updates(self, xml_rel_path, scenario_id):
        self.env.reset()
        self._detect_actuator_layout()
        self.gripper_topology = self._infer_gripper_topology(xml_rel_path)
        self._refresh_additional_gripper_actuators()
        self._refresh_lift_control_bounds()
        self._init_lift_command_state()
        self.lift_zero_offset = self._compute_lift_zero_offset()
        torque_bounds = self._torque_default_bounds_from_model()
        if torque_bounds is not None:
            with self.state.lock:
                self.state.torque_y_min, self.state.torque_y_max = torque_bounds

        self.scenario_player.configure(
            scenario_id=scenario_id,
            xml_rel_path=xml_rel_path,
            nu=self.env.model.nu,
        )
        self._active_scenario_id = self.scenario_player.scenario_id

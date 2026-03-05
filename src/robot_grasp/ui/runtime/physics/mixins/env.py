"""Environment/bootstrap mixin for the UI physics runtime."""

import collections
import xml.etree.ElementTree as ET

import numpy as np
import mujoco

from robot_grasp.simulation.xml_builder import build_active_xml
from robot_grasp.simulation.envs.pinch_task import PinchTaskEnv
from robot_grasp.benchmarks.scenarios import (
    default_camera_for_xml,
    infer_gripper_force_sign,
    infer_sensor_force_signs,
)
from robot_grasp.robots.profiles import infer_sensor_layout
from robot_grasp.sensing.presets import auto_sensor_overrides_for_xml
from robot_grasp.ui.runtime.shared import defaults as ui_defaults


class PhysicsThreadEnvMixin:
    @staticmethod
    def _xml_has_include(xml_path):
        try:
            xml_root = ET.parse(xml_path).getroot()
            return any(child.tag == "include" for child in list(xml_root))
        except (ET.ParseError, OSError, TypeError, ValueError):
            return False

    def _build_active_sensor_config(self, xml_rel_path, xml_path):
        def _normalize_cfg(raw_cfg, default_model="ideal"):
            if isinstance(raw_cfg, dict):
                model_name = str(raw_cfg.get("model", default_model) or default_model).strip() or default_model
                try:
                    channel_idx = int(raw_cfg.get("channel", 0))
                except (TypeError, ValueError):
                    channel_idx = 0
                extra = {k: v for k, v in raw_cfg.items() if k not in {"model", "channel"}}
                return {
                    "model": model_name,
                    "channel": max(0, channel_idx),
                    **extra,
                }

            model_name = str(raw_cfg or default_model).strip() or default_model
            return {
                "model": model_name,
                "channel": 0,
            }

        def _cfg_bool(cfg, key, default):
            val = cfg.get(key, default)
            if isinstance(val, bool):
                return val
            if isinstance(val, (int, float)):
                return bool(val)
            if isinstance(val, str):
                txt = val.strip().lower()
                if txt in {"1", "true", "yes", "y", "on"}:
                    return True
                if txt in {"0", "false", "no", "n", "off"}:
                    return False
            return bool(default)

        has_include = self._xml_has_include(xml_path)
        available_sensors = self._available_sensor_names_from_xml(xml_path)
        self.sensor_layout = infer_sensor_layout(xml_rel_path, sorted(available_sensors))
        with self.state.lock:
            sensor_overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})
            saturation_limits_enabled = bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED))
            sensor_physics_enabled = bool(getattr(self.state, "sensor_physics_enabled", ui_defaults.DEFAULT_SENSOR_PHYSICS_ENABLED))
            sensor_deformation_enabled = bool(getattr(self.state, "sensor_deformation_enabled", ui_defaults.DEFAULT_SENSOR_DEFORMATION_ENABLED))
            sensor_noise_enabled = bool(getattr(self.state, "sensor_noise_enabled", ui_defaults.DEFAULT_SENSOR_NOISE_ENABLED))
            sensor_noise_scale = float(np.clip(float(getattr(self.state, "sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)), ui_defaults.SENSOR_NOISE_SCALE_MIN, ui_defaults.SENSOR_NOISE_SCALE_MAX))

        active_config = {
            k: _normalize_cfg(v)
            for k, v in self.test_config.items()
            if k in available_sensors
        }

        auto_overrides = auto_sensor_overrides_for_xml(
            xml_rel_path=xml_rel_path,
            available_sensors=sorted(available_sensors),
            tactile_tokens=self._plugin_tactile_tokens(),
        )
        for sensor_name, auto_cfg in auto_overrides.items():
            if sensor_name not in available_sensors:
                continue
            active_config[str(sensor_name)] = _normalize_cfg(auto_cfg, default_model="N1_normal")

        for sensor_name, raw_cfg in sensor_overrides.items():
            if sensor_name not in available_sensors or not isinstance(raw_cfg, dict):
                continue

            parsed_cfg = _normalize_cfg(raw_cfg, default_model="ideal")
            model_name = str(parsed_cfg.get("model", "") or "").strip()
            if not model_name:
                continue
            active_config[str(sensor_name)] = parsed_cfg

        for sensor_name in self.sensor_layout.torque_channels:
            if sensor_name not in active_config:
                active_config[sensor_name] = {
                    "model": "ideal",
                    "channel": 0,
                    "enable_physics": False,
                    "enable_deformation": False,
                    "enable_noise": False,
                }

        tactile_tokens = self._plugin_tactile_tokens()
        tactile_candidates = [
            s for s in sorted(available_sensors)
            if any(tok in str(s).lower() for tok in tactile_tokens)
        ]
        for tactile_name in tactile_candidates:
            if tactile_name not in active_config:
                active_config[tactile_name] = {
                    "model": "N1_normal",
                    "channel": 0,
                }

        if not active_config:
            active_config = {
                "tactile_left_tip": {"model": "N1_normal", "channel": 0},
                "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            }

        for sensor_name, cfg in list(active_config.items()):
            if not isinstance(cfg, dict):
                cfg = _normalize_cfg(cfg)

            model_name = str(cfg.get("model", "ideal") or "ideal").strip().lower()
            if model_name == "ideal":
                cfg["enable_physics"] = False
                cfg["enable_deformation"] = False
                cfg["enable_noise"] = False
            else:
                per_sensor_physics = _cfg_bool(cfg, "enable_physics", True)
                effective_physics = bool(sensor_physics_enabled and per_sensor_physics)

                per_sensor_deformation = _cfg_bool(cfg, "enable_deformation", effective_physics)
                effective_deformation = bool(effective_physics and sensor_deformation_enabled and per_sensor_deformation)

                per_sensor_noise = _cfg_bool(cfg, "enable_noise", effective_physics)
                effective_noise = bool(effective_physics and sensor_noise_enabled and per_sensor_noise)

                cfg["enable_physics"] = effective_physics
                cfg["enable_deformation"] = effective_deformation
                cfg["enable_noise"] = effective_noise
                try:
                    per_sensor_noise_scale = float(cfg.get("noise_scale", sensor_noise_scale))
                except (TypeError, ValueError):
                    per_sensor_noise_scale = float(sensor_noise_scale)
                cfg["noise_scale"] = max(0.0, float(per_sensor_noise_scale))
                cfg.setdefault("processor", "auto")

            active_config[sensor_name] = cfg

        self.active_sensor_names = list(active_config.keys())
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
            )
        else:
            self.env = PinchTaskEnv(
                xml_string,
                active_config,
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

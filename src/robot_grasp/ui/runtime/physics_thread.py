"""Physics runtime thread for MuJoCo simulation.

This module hosts `PhysicsThread`, the background loop that keeps simulation,
control, sensing, and rendering in sync with UI state.

High-level responsibilities:
- Build/reset the environment from the selected robot XML.
- Detect actuator/sensor layout and infer robot profile compatibility.
- Run control updates (PID or MPC) and merge them with scenario actions.
- Step MuJoCo at fixed simulation dt and publish frames/telemetry for UI.
- Expose runtime diagnostics in `state.debug_info` for user-facing debugging.
"""

import time
import threading
import numpy as np
import mujoco
import xml.etree.ElementTree as ET
import collections

from robot_grasp.config.settings import ASSETS_DIR
from robot_grasp.config.settings import DATA_DIR
from robot_grasp.utils.xml_generator import generate_active_xml
from robot_grasp.envs.pinch_env import PinchTaskEnv
from robot_grasp.control.controllers import PIDController, RobustGraspMPC
from robot_grasp.config.scenarios import (
    ScenarioPlayer,
    default_camera_for_xml,
    infer_gripper_force_sign,
    infer_sensor_force_signs,
)
from robot_grasp.config.robot_profiles import infer_sensor_layout, profile_detection_report
from robot_grasp.config.robot_control_plugins import (
    plugin_detection_report,
    resolve_robot_control_plugin,
)
from robot_grasp.control.topology import (
    BilateralTopology,
    MultiActuatorTopology,
    SingleActuatorTopology,
    infer_gripper_topology,
)
from robot_grasp.ui.runtime.sensor_utils import (
    available_sensor_names_from_xml,
    compute_side_torque_mean,
    obs_scalar,
    pick_tactile_pair,
    sensor_force_bounds,
    sensor_measurement_bounds,
    torque_scalar,
)
from robot_grasp.ui.runtime.control_utils import (
    distribute_side_command,
    normalize_pair,
)

class PhysicsThread(threading.Thread):
    """Owns the real-time runtime loop used by the UI.

    Why compatibility metadata is stored here:
    - `init_env()` evaluates the selected XML with `profile_detection_report`.
    - The result is cached in `self.compatibility_info` for this runtime session.
    - A small subset is mirrored to `state.debug_info` each control tick so the
        Debug panel can display profile/fallback status immediately.

    This avoids repeated XML/profile parsing in UI code and keeps diagnostics
    tied to the exact environment instance currently running.
    """

    def __init__(self, state):
        super().__init__(daemon=True)
        self.state = state
        
        self.control_rate = 50.0
        self.sim_dt = 0.002
        self.control_steps = int(max(1, (1.0 / self.control_rate) / self.sim_dt))
        
        self.env = None
        self.renderer = None
        self.free_camera = None
        self.scenario_player = ScenarioPlayer()
        self._active_scenario_id = None
        
        self.ctrl = None
        self.gripper_topology = None
        
        # We rely on this basic configuration mapping that we previously established
        self.test_config = {
            "tactile_left_tip":  {"model": "N1_normal", "channel": 0},
            "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            "torque_left_j1":    {"model": "ideal"},
            "torque_left_j2":    {"model": "ideal"},
            "torque_right_j1":   {"model": "ideal"},
            "torque_right_j2":   {"model": "ideal"}
        }
        self.active_sensor_names = []
        self.sys_time = 0.0
        self.lift_zero_offset = 0.0
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None
        self.additional_gripper_indices = []
        self.additional_gripper_dirs = []
        self.lift_cmd_state = None
        self.lift_cmd_vel = 0.0
        self.lift_ctrl_min = -np.inf
        self.lift_ctrl_max = np.inf
        self.lift_max_vel = 0.06
        self.lift_max_acc = 0.35
        self.gripper_force_sign = 1.0
        self.tactile_force_sign = 1.0
        self.sensor_force_signs = {}
        self.sensor_layout = infer_sensor_layout("", [])
        # Snapshot of how the current XML was interpreted by profile detection.
        # This is refreshed on each env load/reset in `init_env`.
        self.compatibility_info = {}
        self.plugin_info = {}
        self.control_plugin = resolve_robot_control_plugin("")
        self._last_xml_rel_path = None
        self._paused_last_render_ts = 0.0
        self._paused_last_camera_sig = None
        self.actuator_name_to_idx = {}
        self.actuator_ctrl_bounds = {}
        self.scenario_stop_tail_s = 1.0
        self.scenario_settle_target_eps = 0.03
        self.scenario_settle_force_eps = 0.05
        self.scenario_settle_hold_s = 0.30
        self._scenario_settle_started_at = None
        self.post_reset_warmup_s = 0.08
        self._post_reset_warmup_remaining = 0
        self._latest_tactile_force_map = {}
        self._smart_force_filtered = 0.0
        self._smart_force_contact = False
        self._smart_force_contact_on = 0.08
        self._smart_force_contact_off = 0.04
        self._smart_force_alpha_contact = 0.35
        self._smart_force_alpha_free = 0.12
        self._smart_force_deadband = 0.015
        self._direct_open_loop_output = 0.0
        self._direct_open_loop_target_met = False
        self._direct_open_loop_feedback_force = 0.0
        self._effective_force_output_limit_value = 0.0

    def _plugin_gripper_tokens(self):
        plugin = getattr(self, "control_plugin", None)
        tokens = tuple(getattr(plugin, "gripper_actuator_tokens", tuple()) or tuple())
        if tokens:
            return tuple(str(tok).lower() for tok in tokens if str(tok))
        return ("finger", "grip", "claw", "j1", "j2", "prox", "dist")

    def _plugin_tactile_tokens(self):
        plugin = getattr(self, "control_plugin", None)
        tokens = tuple(getattr(plugin, "tactile_sensor_tokens", tuple()) or tuple())
        if tokens:
            return tuple(str(tok).lower() for tok in tokens if str(tok))
        return ("tactile", "touch", "fingertip")

    def _detect_actuator_layout(self):
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None
        self.additional_gripper_indices = []
        self.additional_gripper_dirs = []
        self.actuator_name_to_idx = {}
        self.actuator_ctrl_bounds = {}

        if self.env is None or self.env.model is None:
            return

        try:
            nu = int(self.env.model.nu)
            for idx in range(nu):
                name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                lname = str(name or "").lower()
                if name:
                    self.actuator_name_to_idx[str(name)] = int(idx)
                try:
                    ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
                    self.actuator_ctrl_bounds[int(idx)] = (float(ctrlrange[0]), float(ctrlrange[1]))
                except (AttributeError, TypeError, ValueError, IndexError):
                    self.actuator_ctrl_bounds[int(idx)] = (-np.inf, np.inf)
                if self.lift_actuator_idx is None and "lift" in lname:
                    self.lift_actuator_idx = idx

            if nu < 5:
                gripper_tokens = self._plugin_gripper_tokens()
                for idx in range(nu):
                    name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                    lname = str(name or "").lower()
                    if any(tok in lname for tok in gripper_tokens):
                        self.gripper_actuator_idx = idx
                        break
                if self.gripper_actuator_idx is None and nu == 1:
                    self.gripper_actuator_idx = 0
        except (AttributeError, TypeError, ValueError, RuntimeError):
            self.lift_actuator_idx = None
            self.gripper_actuator_idx = None
            self.additional_gripper_indices = []
            self.additional_gripper_dirs = []

    def _infer_additional_gripper_dir(self, actuator_name: str) -> float:
        name = str(actuator_name or "").lower()

        if isinstance(self.gripper_topology, BilateralTopology):
            left_dirs = list(getattr(self.gripper_topology, "left_dirs", []) or [])
            right_dirs = list(getattr(self.gripper_topology, "right_dirs", []) or [])
            left_sign = float(left_dirs[0]) if left_dirs else -1.0
            right_sign = float(right_dirs[0]) if right_dirs else 1.0

            if ("left" in name) or name.startswith("l_"):
                return left_sign
            if ("right" in name) or name.startswith("r_"):
                return right_sign

            # For additional non-lateral fingers (e.g. middle/front/back), default
            # to the inward-closing sign used by the left branch when left/right are
            # opposite, else keep left sign.
            if left_sign * right_sign < 0.0:
                return -abs(left_sign)
            return left_sign

        return -1.0

    def _refresh_additional_gripper_actuators(self):
        self.additional_gripper_indices = []
        self.additional_gripper_dirs = []

        if self.env is None or self.env.model is None:
            return

        try:
            nu = int(self.env.model.nu)
        except (AttributeError, TypeError, ValueError):
            return

        assigned = set()
        if isinstance(self.gripper_topology, BilateralTopology):
            assigned.update(int(i) for i in self.gripper_topology.left_indices)
            assigned.update(int(i) for i in self.gripper_topology.right_indices)
        elif isinstance(self.gripper_topology, MultiActuatorTopology):
            assigned.update(int(i) for i in self.gripper_topology.actuator_indices)

        gripper_tokens = self._plugin_gripper_tokens()
        for idx in range(nu):
            idx = int(idx)
            if self.lift_actuator_idx is not None and idx == int(self.lift_actuator_idx):
                continue
            if idx in assigned:
                continue

            name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
            lname = str(name or "").lower()
            if not lname:
                continue
            if not any(tok in lname for tok in gripper_tokens):
                continue

            self.additional_gripper_indices.append(idx)
            self.additional_gripper_dirs.append(float(self._infer_additional_gripper_dir(lname)))

    def _refresh_lift_control_bounds(self):
        self.lift_ctrl_min = -np.inf
        self.lift_ctrl_max = np.inf

        if self.env is None or self.env.model is None or self.lift_actuator_idx is None:
            return

        try:
            idx = int(self.lift_actuator_idx)
            ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
            self.lift_ctrl_min = float(ctrlrange[0])
            self.lift_ctrl_max = float(ctrlrange[1])
        except (AttributeError, TypeError, ValueError, IndexError):
            self.lift_ctrl_min = -np.inf
            self.lift_ctrl_max = np.inf

    def _init_lift_command_state(self):
        self.lift_cmd_vel = 0.0
        if self.env is None or self.env.data is None or self.lift_actuator_idx is None:
            self.lift_cmd_state = None
            return

        try:
            idx = int(self.lift_actuator_idx)
            curr = float(self.env.data.ctrl[idx])
        except (AttributeError, TypeError, ValueError, IndexError):
            curr = 0.0

        self.lift_cmd_state = float(np.clip(curr, self.lift_ctrl_min, self.lift_ctrl_max))

    def _step_lift_command(self, desired, dt):
        if dt <= 0.0:
            dt = 1.0 / max(self.control_rate, 1e-6)

        desired = float(np.clip(desired, self.lift_ctrl_min, self.lift_ctrl_max))

        if self.lift_cmd_state is None:
            self.lift_cmd_state = desired
            self.lift_cmd_vel = 0.0
            return desired

        curr = float(self.lift_cmd_state)
        err = desired - curr
        if abs(err) < 1e-6:
            self.lift_cmd_state = desired
            self.lift_cmd_vel = 0.0
            return desired

        v_target = float(np.clip(err / dt, -self.lift_max_vel, self.lift_max_vel))
        max_dv = float(max(1e-6, self.lift_max_acc * dt))
        v_next = float(np.clip(v_target, self.lift_cmd_vel - max_dv, self.lift_cmd_vel + max_dv))

        nxt = float(curr + v_next * dt)
        if (err > 0.0 and nxt > desired) or (err < 0.0 and nxt < desired):
            nxt = desired
            v_next = 0.0

        nxt = float(np.clip(nxt, self.lift_ctrl_min, self.lift_ctrl_max))
        self.lift_cmd_state = nxt
        self.lift_cmd_vel = v_next
        return nxt

    def _gripper_control_indices(self):
        if isinstance(self.gripper_topology, BilateralTopology):
            indices = list(self.gripper_topology.left_indices) + list(self.gripper_topology.right_indices)
            indices += list(self.additional_gripper_indices)
        elif isinstance(self.gripper_topology, MultiActuatorTopology):
            indices = list(self.gripper_topology.actuator_indices)
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            indices = [int(self.gripper_topology.gripper_index)]
        elif self.gripper_actuator_idx is not None:
            indices = [int(self.gripper_actuator_idx)]
        else:
            indices = []

        if self.env is None or self.env.model is None:
            return [int(i) for i in indices]

        try:
            nu = int(self.env.model.nu)
        except (AttributeError, TypeError, ValueError):
            return [int(i) for i in indices]

        unique = []
        seen = set()
        for idx in indices:
            i = int(idx)
            if i < 0 or i >= nu or i in seen:
                continue
            seen.add(i)
            unique.append(i)
        return unique

    def _actuator_is_ctrl_limited(self, actuator_idx):
        if self.env is None or self.env.model is None:
            return None
        try:
            return bool(int(self.env.model.actuator_ctrllimited[int(actuator_idx)]))
        except (AttributeError, TypeError, ValueError, IndexError):
            return None

    def _effective_force_output_limit(self, base_limit, target_force):
        limit = float(max(1e-6, abs(float(base_limit))))
        target_mag = float(max(0.0, abs(float(target_force))))
        if target_mag <= limit:
            return limit

        indices = self._gripper_control_indices()
        if not indices:
            return limit

        limited_flags = []
        for idx in indices:
            is_limited = self._actuator_is_ctrl_limited(idx)
            if is_limited is None:
                return limit
            limited_flags.append(bool(is_limited))

        if any(limited_flags):
            return limit

        margin = max(0.05, 0.05 * target_mag)
        return float(max(limit, target_mag + margin))

    def _map_gripper_command_to_ctrl(self, grip_cmd, actuator_idx=None):
        idx = self.gripper_actuator_idx if actuator_idx is None else actuator_idx
        if self.env is None or self.env.model is None or idx is None:
            return float(grip_cmd)

        idx = int(idx)

        try:
            ctrl_limited = bool(int(self.env.model.actuator_ctrllimited[idx]))
        except (AttributeError, TypeError, ValueError, IndexError):
            ctrl_limited = None

        try:
            ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
            cmin, cmax = float(ctrlrange[0]), float(ctrlrange[1])
        except (AttributeError, TypeError, ValueError, IndexError):
            return float(grip_cmd)

        if ctrl_limited is False:
            return float(grip_cmd)

        if not np.isfinite(cmin) or not np.isfinite(cmax):
            return float(grip_cmd)

        if abs(cmax - cmin) <= 1e-12:
            if ctrl_limited is True:
                return float(cmin)
            return float(grip_cmd)

        with self.state.lock:
            out_limit = float(max(1e-6, abs(getattr(self.state, "out_limit", 0.6))))

        cmd_norm = float(np.clip(float(grip_cmd) / out_limit, -1.0, 1.0))
        mapped = cmin + (0.5 * (cmd_norm + 1.0) * (cmax - cmin))
        return float(np.clip(mapped, cmin, cmax))

    @staticmethod
    def _available_sensor_names_from_xml(xml_path):
        return available_sensor_names_from_xml(xml_path)

    @staticmethod
    def _torque_scalar(obs, key):
        return torque_scalar(obs, key)

    @staticmethod
    def _obs_scalar(obs, key):
        return obs_scalar(obs, key)

    def _pick_tactile_pair(self, obs):
        return pick_tactile_pair(obs, self.sensor_layout)

    def _compute_side_torque_mean(self, obs, channels):
        return compute_side_torque_mean(obs, channels, self.sensor_force_signs)

    @staticmethod
    def _sensor_measurement_bounds(active_config):
        return sensor_measurement_bounds(active_config, DATA_DIR)

    @staticmethod
    def _sensor_force_bounds(active_config):
        return sensor_force_bounds(active_config, DATA_DIR)

    def _torque_default_bounds_from_model(self):
        if self.env is None or self.env.model is None:
            return None

        try:
            fr = np.array(self.env.model.actuator_forcerange)
            if fr.size == 0:
                return None
            max_abs = float(np.max(np.abs(fr)))
            if not np.isfinite(max_abs) or max_abs <= 0.0:
                return None
            margin = max(0.1, 0.1 * max_abs)
            return -max_abs - margin, max_abs + margin
        except (AttributeError, TypeError, ValueError):
            return None

    def _compute_lift_zero_offset(self):
        if self.env is None:
            return 0.0

        try:
            if self.lift_actuator_idx is not None and self.env.model is not None:
                idx = int(self.lift_actuator_idx)
                ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
                cmin, cmax = float(ctrlrange[0]), float(ctrlrange[1])

                if cmin <= 0.0 <= cmax:
                    return 0.0

                if (cmin >= 0.0 and cmax > 0.0) or (cmax <= 0.0 and cmin < 0.0):
                    return 0.5 * (cmin + cmax)
        except (AttributeError, TypeError, ValueError, IndexError):
            pass
        return 0.0

    @staticmethod
    def _xml_has_include(xml_path):
        try:
            xml_root = ET.parse(xml_path).getroot()
            return any(child.tag == "include" for child in list(xml_root))
        except (ET.ParseError, OSError, TypeError, ValueError):
            return False

    def _build_active_sensor_config(self, xml_rel_path, xml_path):
        has_include = self._xml_has_include(xml_path)
        available_sensors = self._available_sensor_names_from_xml(xml_path)
        self.sensor_layout = infer_sensor_layout(xml_rel_path, sorted(available_sensors))
        with self.state.lock:
            sensor_overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        active_config = {k: v for k, v in self.test_config.items() if k in available_sensors}

        for sensor_name, raw_cfg in sensor_overrides.items():
            if sensor_name not in available_sensors or not isinstance(raw_cfg, dict):
                continue

            model_name = str(raw_cfg.get("model", "") or "").strip()
            if not model_name:
                continue
            try:
                channel_idx = int(raw_cfg.get("channel", 0))
            except (TypeError, ValueError):
                channel_idx = 0

            active_config[str(sensor_name)] = {
                "model": model_name,
                "channel": max(0, channel_idx),
            }

        for sensor_name in self.sensor_layout.torque_channels:
            if sensor_name not in active_config:
                active_config[sensor_name] = {"model": "ideal"}

        tactile_tokens = self._plugin_tactile_tokens()
        tactile_candidates = [
            s for s in sorted(available_sensors)
            if any(tok in str(s).lower() for tok in tactile_tokens)
        ]
        for tactile_name in tactile_candidates:
            if tactile_name not in active_config:
                active_config[tactile_name] = {"model": "N1_normal", "channel": 0}

        if not active_config:
            active_config = {
                "tactile_left_tip": {"model": "N1_normal", "channel": 0},
                "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            }

        self.active_sensor_names = list(active_config.keys())
        return has_include, active_config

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

    def _create_env_instance(self, has_include, active_config, xml_path, gravity_scale=1.0):
        xml_string = generate_active_xml(
            xml_path,
            self.active_sensor_names,
            gravity_scale=gravity_scale,
            fingertip_solref="0.015 1",
            fingertip_solimp="0.95 0.99 0.001 0.5 2"
        )
        if has_include:
            self.env = PinchTaskEnv(xml_string, active_config, xml_path=xml_path)
        else:
            self.env = PinchTaskEnv(xml_string, active_config)

    def _refresh_sensor_signs(self, xml_rel_path):
        self.gripper_force_sign = float(infer_gripper_force_sign(xml_rel_path))
        with self.state.lock:
            sign_mode = str(getattr(self.state, "sensor_sign_mode", "raw") or "raw").strip().lower()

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
        self.gripper_topology = infer_gripper_topology(
            self.env.model,
            xml_rel_path=xml_rel_path,
            lift_actuator_idx=self.lift_actuator_idx,
            fallback_gripper_idx=self.gripper_actuator_idx,
            gripper_tokens=self._plugin_gripper_tokens(),
        )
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

    def init_env(self):
        """Build or rebuild the active environment from current UI state.

        This method is called on startup and on reset. It refreshes sensor/
        actuator mappings, scenario setup, renderer, camera defaults, and the
        compatibility snapshot used by runtime debug output.
        """
        with self.state.lock:
            xml_rel_path = self.state.xml_file
            render_w = self.state.render_w
            render_h = self.state.render_h
            scenario_id = getattr(self.state, "scenario_id", "manual_hold")
            gravity_scale = float(getattr(self.state, "gravity_scale", 1.0))
            preserve_camera_on_reset = bool(getattr(self.state, "preserve_camera_on_reset", False))
            
        print(f"[Physics] Loading env: {xml_rel_path}")
        # Compute a per-XML compatibility summary used for both logs and UI debug.
        self.compatibility_info = profile_detection_report(xml_rel_path)
        self.control_plugin = resolve_robot_control_plugin(xml_rel_path)
        self.plugin_info = plugin_detection_report(xml_rel_path)
        print(
            "[Compatibility] "
            f"profile={self.compatibility_info.get('detected_profile_id') or 'none'} "
            f"resolved={self.compatibility_info.get('profile_resolved')} "
            f"camera={self.compatibility_info.get('camera_profile')} "
            f"fallback_defaults={self.compatibility_info.get('using_fallback_defaults')}"
        )
        print(
            "[ControlPlugin] "
            f"id={self.plugin_info.get('plugin_id')} "
            f"generic={self.plugin_info.get('plugin_is_generic')} "
            f"profile_match={self.plugin_info.get('plugin_profile_match')}"
        )
        xml_path = f'{ASSETS_DIR}/{xml_rel_path}'
        has_include, active_config = self._build_active_sensor_config(xml_rel_path, xml_path)
        self._apply_sensor_state_buffers(active_config)
        self._create_env_instance(has_include, active_config, xml_path, gravity_scale=gravity_scale)
        self._refresh_sensor_signs(xml_rel_path)
        self._init_renderer(render_w, render_h)
        self._post_env_reset_updates(xml_rel_path, scenario_id)
        self._apply_default_camera_if_needed(xml_rel_path, preserve_camera_on_reset)

        with self.state.lock:
            self.state.preserve_camera_on_reset = False
        self._last_xml_rel_path = str(xml_rel_path)
        self.sys_time = 0.0
        self._scenario_settle_started_at = None
        self._post_reset_warmup_remaining = int(max(1, round(self.post_reset_warmup_s * self.control_rate)))
        self._smart_force_filtered = 0.0
        self._smart_force_contact = False
        self._direct_open_loop_output = 0.0
        self._direct_open_loop_target_met = False
        self._direct_open_loop_feedback_force = 0.0
        self._effective_force_output_limit_value = 0.0

    def init_controllers(self):
        """Instantiate the active controller from current UI configuration."""
        with self.state.lock:
            t_type = self.state.controller_type
            limit = self.state.out_limit
            m_vel = self.state.max_vel
            kp, ki, kd = self.state.pid_kp, self.state.pid_ki, self.state.pid_kd
            H = int(self.state.mpc_horizon)
            q, r = self.state.mpc_q, self.state.mpc_r
            lf, ld = self.state.mpc_lf, self.state.mpc_ld
            target = self.state.target_force
            release_hysteresis = float(getattr(self.state, "release_contact_hysteresis", 0.02))
            release_ramp_time = float(getattr(self.state, "release_transition_ramp_time", 0.15))
            
        if t_type == "PID":
            self.ctrl = PIDController(kp, ki, kd, target, limit, m_vel)
        else:
            self.ctrl = RobustGraspMPC(horizon=H, output_limit=limit, max_velocity=m_vel)
            self.ctrl.Q, self.ctrl.R = q, r
            self.ctrl.L_f, self.ctrl.L_d = lf, ld

        self.ctrl.release_contact_hysteresis = float(np.clip(release_hysteresis, 0.0, 0.2))
        self.ctrl.release_transition_ramp_time = float(np.clip(release_ramp_time, 0.0, 0.6))
        self._direct_open_loop_output = 0.0
        self._direct_open_loop_target_met = False
        self._direct_open_loop_feedback_force = 0.0
        self._effective_force_output_limit_value = float(max(1e-6, abs(float(getattr(self.ctrl, "output_limit", 0.6)))))

    def sync_controller_params(self):
        """Push live UI parameters into controllers and return a control config.

        Returns a dict consumed by the main loop so downstream helpers work from
        one consistent snapshot of control targets and topology gains.
        """
        with self.state.lock:
            ctrl_type = self.state.controller_type
            control_mode = getattr(self.state, "control_mode", "Force")
            force_command_mode = str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop")
            if force_command_mode not in {"Closed-loop", "Open-loop"}:
                force_command_mode = "Closed-loop"
            target = self.state.target_force
            pos_target = getattr(self.state, "position_target", 0.0)
            lift_target = float(getattr(self.state, "lift_target", -0.035))
            xml_control_values = dict(getattr(self.state, "xml_control_values", {}) or {})
            prox_w = float(getattr(self.state, "topology_prox_weight", 0.6))
            dist_w = float(getattr(self.state, "topology_dist_weight", 0.4))
            bal_gain = float(getattr(self.state, "topology_balance_gain", 0.15))
            cross_gain = float(getattr(self.state, "topology_cross_coupling", 0.10))
            self.ctrl.output_limit = self.state.out_limit
            self.ctrl.max_velocity = self.state.max_vel
            self.ctrl.release_contact_hysteresis = float(np.clip(getattr(self.state, "release_contact_hysteresis", 0.02), 0.0, 0.2))
            self.ctrl.release_transition_ramp_time = float(np.clip(getattr(self.state, "release_transition_ramp_time", 0.15), 0.0, 0.6))
            if ctrl_type == "PID":
                self.ctrl.kp = self.state.pid_kp
                self.ctrl.ki = self.state.pid_ki
                self.ctrl.kd = self.state.pid_kd
            else:
                self.ctrl.Q = self.state.mpc_q
                self.ctrl.R = self.state.mpc_r
                self.ctrl.L_f = self.state.mpc_lf
                self.ctrl.L_d = self.state.mpc_ld
            return {
                "target_force": target,
                "control_type": ctrl_type,
                "control_mode": control_mode,
                "force_command_mode": force_command_mode,
                "position_target": pos_target,
                "lift_target": lift_target,
                "xml_control_values": xml_control_values,
                "prox_weight": prox_w,
                "dist_weight": dist_w,
                "balance_gain": bal_gain,
                "cross_gain": cross_gain,
            }

    @staticmethod
    def _normalize_pair(a, b):
        return normalize_pair(a, b)

    @staticmethod
    def _distribute_side_command(cmd, actuator_indices, actuator_dirs, prox_w=None, dist_w=None):
        return distribute_side_command(cmd, actuator_indices, actuator_dirs, prox_w=prox_w, dist_w=dist_w)

    @staticmethod
    def _actuator_joint_rank(name: str) -> int:
        lname = str(name or "").lower()
        if ("j1" in lname) or ("prox" in lname) or ("base" in lname):
            return 0
        if ("j2" in lname) or ("dist" in lname) or ("tip" in lname):
            return 1
        return 2

    @staticmethod
    def _multi_finger_key(name: str, idx: int) -> str:
        lname = str(name or "").lower()
        if lname.startswith("cmd_"):
            lname = lname[4:]

        for token in ("_j1", "_j2", "_prox", "_dist"):
            if token in lname:
                head = lname.split(token, 1)[0].strip("_")
                if head:
                    return head

        parts = [p for p in lname.split("_") if p]
        if parts:
            return parts[0]
        return f"act_{int(idx)}"

    @staticmethod
    def _tactile_group_key(name: str) -> str:
        lname = str(name or "").lower().strip()
        for prefix in ("tactile_", "touch_", "site_touch_"):
            if lname.startswith(prefix):
                lname = lname[len(prefix):]
                break
        for suffix in ("_tip", "_pad", "_touch"):
            if lname.endswith(suffix):
                lname = lname[: -len(suffix)]
        parts = [p for p in lname.split("_") if p]
        return parts[0] if parts else lname

    def _group_force_balance_scales(self, group_keys, balance_gain):
        keys = [str(k) for k in group_keys if str(k)]
        if not keys:
            return {}

        tactile = {
            self._tactile_group_key(k): float(v)
            for k, v in dict(self._latest_tactile_force_map or {}).items()
        }
        if not tactile:
            return {k: 1.0 for k in keys}

        group_force = {k: float(tactile.get(str(k), 0.0)) for k in keys}
        values = np.array([group_force[k] for k in keys], dtype=np.float64)
        if values.size <= 1:
            return {k: 1.0 for k in keys}

        mean_force = float(np.mean(values))
        denom = max(1e-6, abs(mean_force), float(np.max(np.abs(values))), 0.1)
        gain = float(np.clip(float(balance_gain), 0.0, 1.5))

        scales = {}
        for key in keys:
            norm_deficit = (mean_force - float(group_force[key])) / denom
            scales[str(key)] = float(np.clip(1.0 + (gain * norm_deficit), 0.65, 1.35))
        return scales

    def _multi_topology_groups(self):
        if not isinstance(self.gripper_topology, MultiActuatorTopology):
            return []

        indices = [int(i) for i in self.gripper_topology.actuator_indices]
        dirs = [float(v) for v in self.gripper_topology.actuator_dirs]
        if not indices:
            return []

        if len(dirs) < len(indices):
            last = float(dirs[-1]) if dirs else 1.0
            dirs = dirs + [last] * (len(indices) - len(dirs))
        dir_map = {int(i): float(v) for i, v in zip(indices, dirs)}

        grouped = {}
        for idx in indices:
            name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, int(idx))
            key = self._multi_finger_key(str(name or ""), int(idx))
            grouped.setdefault(key, []).append(int(idx))

        out = []
        for key in sorted(grouped.keys()):
            sorted_indices = sorted(
                grouped[key],
                key=lambda i: self._actuator_joint_rank(
                    str(mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, int(i)) or "")
                ),
            )
            sorted_dirs = [float(dir_map.get(int(i), 1.0)) for i in sorted_indices]
            out.append((str(key), sorted_indices, sorted_dirs))
        return out

    def _topology_joint_offsets(self, cmd, model_cfg):
        if isinstance(self.gripper_topology, MultiActuatorTopology):
            prox_w, dist_w = self._normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
            cmd = float(cmd)
            groups = self._multi_topology_groups()
            balance = self._group_force_balance_scales(
                [g[0] for g in groups],
                model_cfg.get("balance_gain", 0.0),
            )
            offsets = {}
            for group_key, group_indices, group_dirs in groups:
                group_cmd = float(cmd) * float(balance.get(str(group_key), 1.0))
                offsets.update(
                    self._distribute_side_command(
                        group_cmd,
                        group_indices,
                        group_dirs,
                        prox_w=prox_w,
                        dist_w=dist_w,
                    )
                )
            return offsets

        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        prox_w, dist_w = self._normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
        cmd = float(cmd)

        offsets = {}
        offsets.update(
            self._distribute_side_command(
                cmd,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )
        offsets.update(
            self._distribute_side_command(
                cmd,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )

        if self.additional_gripper_indices:
            offsets.update(
                self._distribute_side_command(
                    cmd,
                    self.additional_gripper_indices,
                    self.additional_gripper_dirs,
                    prox_w=prox_w,
                    dist_w=dist_w,
                )
            )

        return offsets

    def _direct_joint_offsets(self, cmd):
        if isinstance(self.gripper_topology, MultiActuatorTopology):
            offsets = {}
            for _group_key, group_indices, group_dirs in self._multi_topology_groups():
                offsets.update(
                    self._distribute_side_command(
                        float(cmd),
                        group_indices,
                        group_dirs,
                    )
                )
            return offsets

        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        cmd = float(cmd)

        offsets = {}
        offsets.update(
            self._distribute_side_command(
                cmd,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
            )
        )
        offsets.update(
            self._distribute_side_command(
                cmd,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
            )
        )

        if self.additional_gripper_indices:
            offsets.update(
                self._distribute_side_command(
                    cmd,
                    self.additional_gripper_indices,
                    self.additional_gripper_dirs,
                )
            )

        return offsets

    def _active_tactile_channels(self, obs):
        configured = [
            str(ch) for ch in getattr(self.sensor_layout, "tactile_channels", [])
            if str(ch) in obs
        ]
        if configured:
            return configured

        fallback = sorted([
            str(k) for k in obs.keys()
            if ("tactile" in str(k).lower()) or ("touch" in str(k).lower())
        ])
        return fallback

    def _tactile_force_from_adc(self, channel, adc_value):
        channel = str(channel)
        adc_value = float(adc_value)

        if channel in self.env.sensor_processors:
            force_value = float(self.env.sensor_processors[channel].infer_force(adc_value))
        else:
            force_value = adc_value

        channel_sign = float(self.sensor_force_signs.get(channel, self.tactile_force_sign))
        return float(channel_sign * force_value)

    def _raw_sensor_scalar(self, sensor_name):
        if self.env is None or self.env.model is None or self.env.data is None:
            return None

        sensor_name = str(sensor_name or "")
        if not sensor_name:
            return None

        try:
            sensor_id = mujoco.mj_name2id(self.env.model, mujoco.mjtObj.mjOBJ_SENSOR, sensor_name)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return None
        if sensor_id < 0:
            return None

        try:
            adr = int(self.env.model.sensor_adr[sensor_id])
            dim = int(self.env.model.sensor_dim[sensor_id])
        except (AttributeError, TypeError, ValueError, IndexError):
            return None
        if dim <= 0:
            return None

        try:
            raw = np.array(self.env.data.sensordata[adr:adr + dim], dtype=np.float64).flatten()
        except (AttributeError, TypeError, ValueError, IndexError):
            return None
        if raw.size == 0:
            return None
        if raw.size >= 3:
            axis = int(np.argmax(np.abs(raw)))
            return float(raw[axis])
        return float(raw[0])

    def _ideal_tactile_force(self, channel):
        raw_force = self._raw_sensor_scalar(channel)
        if raw_force is None:
            return None
        channel_sign = float(self.sensor_force_signs.get(channel, self.tactile_force_sign))
        return float(channel_sign * float(raw_force))

    @staticmethod
    def _aggregate_tactile_force(force_values):
        if not force_values:
            return 0.0

        values = np.array([float(v) for v in force_values], dtype=np.float64)
        if values.size == 1:
            return float(values[0])

        if values.size >= 3:
            # Multi-finger grasp balancing: avoid letting one/two highly-loaded
            # fingers satisfy the global force target too early.
            mean_f = float(np.mean(values))
            q25_f = float(np.percentile(values, 25.0))
            return float((0.65 * q25_f) + (0.35 * mean_f))

        avg_f = float(np.mean(values))
        max_f = float(np.max(values))
        min_f = float(np.min(values))
        imbalance = abs(max_f - min_f)
        blend = float(np.clip(imbalance / 1.2, 0.0, 1.0))
        return float((blend * max_f) + ((1.0 - blend) * avg_f))

    def _compute_force_observation(self, obs):
        tactile_adc = {}
        tactile_force = {}
        tactile_ideal_force = {}

        for channel in self._active_tactile_channels(obs):
            scalar = self._obs_scalar(obs, channel)
            if scalar is None:
                continue
            tactile_adc[channel] = float(scalar)
            tactile_force[channel] = self._tactile_force_from_adc(channel, scalar)
            ideal_force = self._ideal_tactile_force(channel)
            if ideal_force is not None:
                tactile_ideal_force[channel] = float(ideal_force)

        raw_smart_force = self._aggregate_tactile_force(list(tactile_force.values()))
        raw_ideal_force = self._aggregate_tactile_force(list(tactile_ideal_force.values()))
        peak_force = float(max((abs(float(v)) for v in tactile_force.values()), default=0.0))
        smart_force = self._stabilize_smart_force(raw_smart_force, peak_force)
        return (
            float(smart_force),
            float(raw_smart_force),
            float(peak_force),
            dict(tactile_adc),
            dict(tactile_force),
            float(raw_ideal_force),
            dict(tactile_ideal_force),
        )

    def _stabilize_smart_force(self, raw_force, peak_force):
        raw = max(0.0, float(raw_force))
        peak = max(0.0, float(peak_force))

        if self._smart_force_contact:
            if peak < self._smart_force_contact_off:
                self._smart_force_contact = False
        else:
            if peak > self._smart_force_contact_on:
                self._smart_force_contact = True

        alpha = self._smart_force_alpha_contact if self._smart_force_contact else self._smart_force_alpha_free
        self._smart_force_filtered = (alpha * raw) + ((1.0 - alpha) * float(self._smart_force_filtered))

        if (not self._smart_force_contact) and (abs(self._smart_force_filtered) < self._smart_force_deadband):
            self._smart_force_filtered = 0.0

        return float(self._smart_force_filtered)

    def _adc_zero_baseline(self, sensor_key, fallback_adc=0.0):
        if not sensor_key:
            return float(fallback_adc)
        processor = getattr(self.env, "sensor_processors", {}).get(sensor_key)
        if processor is None:
            return float(fallback_adc)
        if hasattr(processor, "zero_adc"):
            try:
                return float(getattr(processor, "zero_adc"))
            except (TypeError, ValueError):
                pass
        if hasattr(processor, "min_val"):
            try:
                return float(getattr(processor, "min_val"))
            except (TypeError, ValueError):
                pass
        return float(fallback_adc)

    def _snapshot_env_state(self):
        snap = {
            "qpos": np.array(self.env.data.qpos, copy=True),
            "qvel": np.array(self.env.data.qvel, copy=True),
            "ctrl": np.array(self.env.data.ctrl, copy=True),
            "time": float(self.env.data.time),
            "sys_time": float(self.sys_time),
            "lift_cmd_state": self.lift_cmd_state,
            "lift_cmd_vel": float(self.lift_cmd_vel),
        }
        if self.env.model.na > 0:
            snap["act"] = np.array(self.env.data.act, copy=True)
        else:
            snap["act"] = None
        return snap

    def _restore_env_state(self, snap):
        self.env.data.qpos[:] = snap["qpos"]
        self.env.data.qvel[:] = snap["qvel"]
        self.env.data.ctrl[:] = snap["ctrl"]
        if snap.get("act") is not None and self.env.model.na > 0:
            self.env.data.act[:] = snap["act"]
        self.env.data.time = float(snap.get("time", 0.0))
        mujoco.mj_forward(self.env.model, self.env.data)
        self.sys_time = float(snap.get("sys_time", self.sys_time))
        self.lift_cmd_state = snap.get("lift_cmd_state", self.lift_cmd_state)
        self.lift_cmd_vel = float(snap.get("lift_cmd_vel", self.lift_cmd_vel))

    def capture_frame(self):
        if self.renderer is None: return
        try:
            with self.state.lock:
                camera_mode = getattr(self.state, "camera_mode", "auto")
                camera_id = int(getattr(self.state, "camera_id", 0))
                azimuth = float(getattr(self.state, "camera_azimuth", 90.0))
                elevation = float(getattr(self.state, "camera_elevation", -15.0))
                distance = float(getattr(self.state, "camera_distance", 0.5))
                lookat_x = float(getattr(self.state, "camera_lookat_x", 0.0))
                lookat_y = float(getattr(self.state, "camera_lookat_y", 0.0))
                lookat_z = float(getattr(self.state, "camera_lookat_z", 0.05))

            if self.free_camera is None:
                self.free_camera = mujoco.MjvCamera()
                mujoco.mjv_defaultCamera(self.free_camera)

            self.free_camera.azimuth = azimuth
            self.free_camera.elevation = elevation
            self.free_camera.distance = max(0.01, distance)
            self.free_camera.lookat[:] = np.array([lookat_x, lookat_y, lookat_z], dtype=np.float64)

            use_fixed = False
            if camera_mode == "fixed":
                use_fixed = self.env.model.ncam > 0
            elif camera_mode == "free":
                use_fixed = False
            else:
                use_fixed = self.env.model.ncam > 0

            if use_fixed:
                max_cam = max(0, self.env.model.ncam - 1)
                cam_id = int(np.clip(camera_id, 0, max_cam))
                self.renderer.update_scene(self.env.data, camera=cam_id)
            else:
                self.renderer.update_scene(self.env.data, camera=self.free_camera)
                
            pixels = self.renderer.render() # (H, W, 3) uint8
            
            # DearPyGui dynamics textures expect RGBA float32 from 0.0 to 1.0
            rgba = np.ones((self.state.render_h, self.state.render_w, 4), dtype=np.float32)
            rgba[:, :, :3] = pixels / 255.0
            flat = rgba.flatten()
            
            with self.state.lock:
                self.state.frame_buffer = flat
                self.state.frame_ready = True
                
        except (AttributeError, RuntimeError, TypeError, ValueError):
            # Only print occasionally to not flood console
            pass

    def _wait_for_xml_selection(self):
        while True:
            with self.state.lock:
                if self.state.xml_file:
                    return
            time.sleep(0.1)

    def _loop_state_snapshot(self):
        with self.state.lock:
            return {
                "mode": self.state.mode,
                "reset_flag": self.state.reset_flag,
                "controller_type": self.state.controller_type,
                "scenario_id": getattr(self.state, "scenario_id", "manual_hold"),
                "xml_rel_path": self.state.xml_file,
            }

    def _camera_signature(self):
        with self.state.lock:
            return (
                str(getattr(self.state, "camera_mode", "free")),
                int(getattr(self.state, "camera_id", 0)),
                round(float(getattr(self.state, "camera_azimuth", 0.0)), 4),
                round(float(getattr(self.state, "camera_elevation", 0.0)), 4),
                round(float(getattr(self.state, "camera_distance", 0.0)), 4),
                round(float(getattr(self.state, "camera_lookat_x", 0.0)), 4),
                round(float(getattr(self.state, "camera_lookat_y", 0.0)), 4),
                round(float(getattr(self.state, "camera_lookat_z", 0.0)), 4),
            )

    def _refresh_paused_frame_if_needed(self):
        now = time.time()
        cam_sig = self._camera_signature()
        camera_changed = (cam_sig != self._paused_last_camera_sig)
        periodic_refresh_due = (now - self._paused_last_render_ts) >= 0.12
        if camera_changed or periodic_refresh_due:
            self.capture_frame()
            self._paused_last_render_ts = now
            self._paused_last_camera_sig = cam_sig
        time.sleep(0.03)

    def _sync_scenario_if_needed(self, scenario_id, xml_rel_path):
        if scenario_id != self._active_scenario_id:
            self.scenario_player.configure(
                scenario_id=scenario_id,
                xml_rel_path=xml_rel_path,
                nu=self.env.model.nu,
            )
            self._active_scenario_id = self.scenario_player.scenario_id
            self._scenario_settle_started_at = None

    def _scenario_should_pause(self, scenario_t_max, target, smart_force, peak_force):
        if scenario_t_max is None:
            self._scenario_settle_started_at = None
            return False

        stop_time = float(scenario_t_max) + float(max(0.0, self.scenario_stop_tail_s))
        if float(self.sys_time) <= stop_time:
            self._scenario_settle_started_at = None
            return False

        target_near_zero = abs(float(target)) <= float(self.scenario_settle_target_eps)
        measured_peak = max(abs(float(smart_force)), abs(float(peak_force)))
        measured_near_zero = measured_peak <= float(self.scenario_settle_force_eps)

        if target_near_zero and measured_near_zero:
            if self._scenario_settle_started_at is None:
                self._scenario_settle_started_at = float(self.sys_time)
            return (float(self.sys_time) - float(self._scenario_settle_started_at)) >= float(self.scenario_settle_hold_s)

        self._scenario_settle_started_at = None
        return False

    def _sync_target_force_from_scenario(self):
        scenario = getattr(self.scenario_player, "scenario", None)
        if scenario is None:
            return
        if str(getattr(self.scenario_player, "scenario_id", "manual_hold")) == "manual_hold":
            return

        t_force = getattr(scenario, "target_force_times", None)
        v_force = getattr(scenario, "target_force_values", None)
        if t_force is None or v_force is None:
            return
        if len(t_force) == 0 or len(v_force) == 0:
            return

        desired_target = float(np.interp(self.sys_time, t_force, v_force))
        desired_target = float(max(0.0, desired_target))

        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", "Force") or "Force")
            ui_active = bool(getattr(self.state, "ui_target_force_active", False))
            auto_target_enabled = bool(getattr(self.state, "scenario_auto_target_force", True))
            if control_mode != "Force" or ui_active or (not auto_target_enabled):
                return
            self.state.target_force = desired_target

    def _scenario_max_time(self):
        scenario = getattr(self.scenario_player, "scenario", None)
        scenario_id = str(getattr(self.scenario_player, "scenario_id", "manual_hold"))
        if scenario is None or scenario_id == "manual_hold":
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

    def _compute_gripper_commands(self, control_cfg, measured_force, ideal_force=None):
        target = control_cfg["target_force"]
        ctrl_type = control_cfg["control_type"]
        control_mode = control_cfg["control_mode"]
        force_command_mode = str(control_cfg.get("force_command_mode", "Closed-loop") or "Closed-loop")
        position_target = control_cfg["position_target"]

        if control_mode == "Position":
            grip_cmd = float(position_target)
            grip_cmd = float(self.gripper_force_sign * float(grip_cmd))
            self._direct_open_loop_output = 0.0
            self._direct_open_loop_target_met = False
            self._direct_open_loop_feedback_force = 0.0
            self._effective_force_output_limit_value = 0.0
        else:
            base_limit = float(getattr(self.ctrl, "output_limit", control_cfg.get("out_limit", 0.6)))
            effective_limit = self._effective_force_output_limit(base_limit, target)
            if hasattr(self.ctrl, "output_limit"):
                self.ctrl.output_limit = float(effective_limit)
            self._effective_force_output_limit_value = float(effective_limit)

            if force_command_mode == "Open-loop":
                feedback_force = measured_force if ideal_force is None else ideal_force
                feedback_force = max(0.0, float(feedback_force))
                self._direct_open_loop_feedback_force = float(feedback_force)

                intent_policy = getattr(self.ctrl, "intent_policy", None)
                if intent_policy is None or not hasattr(intent_policy, "open_loop_direct_command"):
                    self._direct_open_loop_target_met = False
                    grip_cmd = float(self.gripper_force_sign * float(target))
                else:
                    command_du, new_output, target_met = intent_policy.open_loop_direct_command(
                        last_output=float(self._direct_open_loop_output),
                        ideal_force=float(feedback_force),
                        target_f0=float(target),
                        dt=1.0 / self.control_rate,
                        output_limit=float(effective_limit),
                        max_velocity=float(getattr(self.ctrl, "max_velocity", 2.0)),
                    )
                    self._direct_open_loop_output = float(new_output)
                    self._direct_open_loop_target_met = bool(target_met)
                    if hasattr(self.ctrl, "last_p"):
                        self.ctrl.last_p = float(command_du)
                    if hasattr(self.ctrl, "last_i"):
                        self.ctrl.last_i = 0.0
                    if hasattr(self.ctrl, "last_d"):
                        self.ctrl.last_d = 0.0
                    if hasattr(self.ctrl, "last_error"):
                        self.ctrl.last_error = float(max(0.0, float(target)) - feedback_force)
                    if hasattr(self.ctrl, "last_output"):
                        self.ctrl.last_output = float(new_output)
                    grip_cmd = float(self.gripper_force_sign * float(new_output))
            else:
                if ctrl_type == "PID":
                    grip_cmd = self.ctrl.update(measured_force, 1.0 / self.control_rate, target)
                else:
                    horizon_targets = [target] * getattr(self.ctrl, "N", 4)
                    grip_cmd = self.ctrl.update(measured_force, 1.0 / self.control_rate, target_force=horizon_targets)
                grip_cmd = float(self.gripper_force_sign * float(grip_cmd))
                self._direct_open_loop_output = float(grip_cmd) * float(self.gripper_force_sign)
                self._direct_open_loop_target_met = False
                self._direct_open_loop_feedback_force = 0.0
        return float(grip_cmd)

    def _neutralize_force_mode_gripper_action(self, action, control_mode):
        if control_mode != "Force":
            return

        if isinstance(self.gripper_topology, BilateralTopology):
            for idx in list(self.gripper_topology.left_indices) + list(self.gripper_topology.right_indices):
                if 0 <= int(idx) < action.shape[0]:
                    action[int(idx)] = 0.0
            for idx in self.additional_gripper_indices:
                if 0 <= int(idx) < action.shape[0]:
                    action[int(idx)] = 0.0
            return

        if isinstance(self.gripper_topology, MultiActuatorTopology):
            for idx in self.gripper_topology.actuator_indices:
                if 0 <= int(idx) < action.shape[0]:
                    action[int(idx)] = 0.0
            return

        if isinstance(self.gripper_topology, SingleActuatorTopology):
            g_idx = int(self.gripper_topology.gripper_index)
            if 0 <= g_idx < action.shape[0]:
                action[g_idx] = 0.0
            return

        if self.gripper_actuator_idx is not None and action.shape[0] > int(self.gripper_actuator_idx):
            action[int(self.gripper_actuator_idx)] = 0.0

    def _apply_lift_command(self, action, control_cfg):
        if self.lift_actuator_idx is None or action.shape[0] <= int(self.lift_actuator_idx):
            return

        lift_idx = int(self.lift_actuator_idx)
        if self._active_scenario_id == "manual_hold":
            desired_lift = float(control_cfg.get("lift_target", action[lift_idx])) + float(self.lift_zero_offset)
            action[lift_idx] = self._step_lift_command(desired_lift, 1.0 / self.control_rate)
        else:
            desired_lift = float(action[lift_idx]) + float(self.lift_zero_offset)
            action[lift_idx] = float(np.clip(desired_lift, self.lift_ctrl_min, self.lift_ctrl_max))
            self.lift_cmd_state = float(action[lift_idx])
            self.lift_cmd_vel = 0.0

    def _apply_position_mode_xml_controls(self, action, control_mode, xml_control_values):
        if control_mode != "Position" or not isinstance(xml_control_values, dict):
            return

        blocked_indices = set()
        if self.lift_actuator_idx is not None:
            blocked_indices.add(int(self.lift_actuator_idx))
        if isinstance(self.gripper_topology, BilateralTopology):
            blocked_indices.update(int(i) for i in self.gripper_topology.left_indices)
            blocked_indices.update(int(i) for i in self.gripper_topology.right_indices)
            blocked_indices.update(int(i) for i in self.additional_gripper_indices)
        elif isinstance(self.gripper_topology, MultiActuatorTopology):
            blocked_indices.update(int(i) for i in self.gripper_topology.actuator_indices)
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            blocked_indices.add(int(self.gripper_topology.gripper_index))

        for actuator_name, raw_value in xml_control_values.items():
            idx = self.actuator_name_to_idx.get(str(actuator_name))
            if idx is None:
                continue
            if not (0 <= int(idx) < action.shape[0]):
                continue
            if int(idx) in blocked_indices:
                continue
            lo, hi = self.actuator_ctrl_bounds.get(int(idx), (-np.inf, np.inf))
            action[int(idx)] = float(np.clip(float(raw_value), lo, hi))

    def _apply_gripper_topology_control(self, action, control_mode, grip_cmd, control_cfg):
        joint_offsets = {}
        if isinstance(self.gripper_topology, (BilateralTopology, MultiActuatorTopology)):
            if control_mode == "Position":
                joint_offsets = self._direct_joint_offsets(grip_cmd)
            else:
                joint_offsets = self._topology_joint_offsets(grip_cmd, control_cfg)
            for idx, delta in joint_offsets.items():
                if 0 <= idx < action.shape[0]:
                    action[idx] += delta
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            g_idx = int(self.gripper_topology.gripper_index)
            if 0 <= g_idx < action.shape[0]:
                action[g_idx] = self._map_gripper_command_to_ctrl(grip_cmd, actuator_idx=g_idx)
        elif self.gripper_actuator_idx is not None and action.shape[0] > int(self.gripper_actuator_idx):
            action[int(self.gripper_actuator_idx)] = self._map_gripper_command_to_ctrl(grip_cmd)
        return joint_offsets

    def _named_joint_offsets(self, joint_offsets):
        joint_offset_named = {}
        for idx, delta in joint_offsets.items():
            act_name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
            key = act_name if act_name else f"act_{idx}"
            joint_offset_named[key] = float(delta)
        return joint_offset_named

    def _append_plot_and_debug(
        self,
        obs,
        target,
        smart_force,
        raw_smart_force,
        raw_ideal_force,
        raw_peak_force,
        grip_cmd,
        control_cfg,
        joint_offset_named,
        tactile_adc_map,
        tactile_force_map,
        tactile_ideal_force_map,
    ):
        """Append runtime traces and publish a UI-consumable debug snapshot.

        Compatibility keys included here are displayed in the Debug panel to help
        users understand whether a robot XML matched a known profile or used
        generic fallback defaults.
        """
        ctrl_type = control_cfg["control_type"]
        control_mode = control_cfg["control_mode"]
        force_command_mode = str(control_cfg.get("force_command_mode", "Closed-loop") or "Closed-loop")
        position_target = control_cfg["position_target"]

        with self.state.lock:
            self.state.plot_data["time"].append(self.sys_time)
            self.state.plot_data["target_force"].append(target)
            self.state.plot_data["meas_force"].append(smart_force)
            self.state.plot_data["force_filtered"].append(float(smart_force))
            self.state.plot_data["force_raw_aggregate"].append(float(raw_smart_force))
            self.state.plot_data["force_raw_peak"].append(float(raw_peak_force))
            self.state.plot_data["force_ideal"].append(float(raw_ideal_force))

            for channel in self.state.tactile_channels:
                val = self._obs_scalar(obs, channel)
                self.state.tactile_data[channel].append(float(0.0 if val is None else val))
                force_val = None
                if isinstance(tactile_force_map, dict):
                    force_val = tactile_force_map.get(channel)
                self.state.tactile_force_data[channel].append(float(0.0 if force_val is None else force_val))

            for channel in self.state.torque_channels:
                val = self._torque_scalar(obs, channel)
                if val is None:
                    val = self._obs_scalar(obs, channel)
                if val is None:
                    torque_val = 0.0
                else:
                    torque_val = float(val) * float(self.sensor_force_signs.get(channel, 1.0))
                self.state.torque_data[channel].append(float(torque_val))

            self.state.debug_info = {
                "mode": str(control_mode),
                "force_command_mode": str(force_command_mode),
                "controller": str(ctrl_type),
                "target_force": float(target),
                "smart_force": float(smart_force),
                "raw_force_aggregate": float(raw_smart_force),
                "raw_force_peak": float(raw_peak_force),
                "ideal_force": float(raw_ideal_force),
                "open_loop_feedback_force": float(self._direct_open_loop_feedback_force),
                "open_loop_target_met": bool(self._direct_open_loop_target_met),
                "effective_force_output_limit": float(self._effective_force_output_limit_value),
                "grip_cmd": float(grip_cmd),
                "position_target": float(position_target),
                "lift_target": float(control_cfg.get("lift_target", 0.0)),
                "lift_cmd": float(self.lift_cmd_state if self.lift_cmd_state is not None else 0.0),
                "lift_cmd_vel": float(self.lift_cmd_vel),
                "lift_zero_offset": float(self.lift_zero_offset),
                "gripper_force_sign": float(self.gripper_force_sign),
                "tactile_force_sign": float(self.tactile_force_sign),
                "sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", "raw")),
                "gripper_topology": str(type(self.gripper_topology).__name__),
                "scenario_id": str(self._active_scenario_id),
                "active_tactile_channels": list(getattr(self.state, "tactile_channels", [])),
                "tactile_adc_map": {k: float(v) for k, v in sorted((tactile_adc_map or {}).items())},
                "tactile_force_map": {k: float(v) for k, v in sorted((tactile_force_map or {}).items())},
                "tactile_ideal_force_map": {k: float(v) for k, v in sorted((tactile_ideal_force_map or {}).items())},
                "active_torque_channels": list(self.state.torque_channels),
                "joint_offsets": joint_offset_named,
                # Compatibility summary (from `profile_detection_report` in init_env).
                "compat_profile": str(self.compatibility_info.get("detected_profile_id") or "none"),
                "compat_profile_resolved": bool(self.compatibility_info.get("profile_resolved", False)),
                "compat_camera_profile": str(self.compatibility_info.get("camera_profile") or "workspace_default"),
                "compat_fallback_defaults": bool(self.compatibility_info.get("using_fallback_defaults", True)),
                "control_plugin_id": str(self.plugin_info.get("plugin_id") or "generic"),
                "control_plugin_generic": bool(self.plugin_info.get("plugin_is_generic", True)),
                "control_plugin_profile_match": bool(self.plugin_info.get("plugin_profile_match", False)),
            }

            self.state.plot_data["ctrl_error"].append(self.ctrl.last_error)
            self.state.plot_data["ctrl_total"].append(self.ctrl.last_output)
            self.state.plot_data["ctrl_p"].append(self.ctrl.last_p)
            self.state.plot_data["ctrl_i"].append(self.ctrl.last_i)
            self.state.plot_data["ctrl_d"].append(self.ctrl.last_d)

    def run(self):
        """Execute the perpetual physics/control/render loop.

        Loop order per tick:
        1) Handle reset/controller changes and pause mode.
        2) Sample observations and compute force estimates.
        3) Build action from scenario + controller/topology overrides.
        4) Step simulation for `control_steps`, render a frame, publish traces.
        5) Auto-pause when scripted scenarios complete and settle.
        """
        self._wait_for_xml_selection()
            
        self.init_env()
        self.init_controllers()
        
        with self.state.lock:
            last_ctrl_type = self.state.controller_type
            
        while True:
            loop_state = self._loop_state_snapshot()
            mode = loop_state["mode"]
            reset_flag = loop_state["reset_flag"]
            curr_ctrl = loop_state["controller_type"]
                
            if reset_flag:
                self.init_env()
                self.init_controllers()
                self.capture_frame()
                with self.state.lock:
                    self.state.reset_flag = False
                    mode = self.state.mode
                    
            if curr_ctrl != last_ctrl_type:
                self.init_controllers()
                last_ctrl_type = curr_ctrl

            if mode == "pause":
                self._refresh_paused_frame_if_needed()
                continue

            self._sync_scenario_if_needed(loop_state["scenario_id"], loop_state["xml_rel_path"])
            self._sync_target_force_from_scenario()

            control_cfg = self.sync_controller_params()
            target = float(control_cfg.get("target_force", 0.0))
            control_mode = str(control_cfg.get("control_mode", "Force") or "Force")
            xml_control_values = dict(control_cfg.get("xml_control_values", {}) or {})
            controller_override_active = control_mode in {"Force", "Position"}

            obs = self.env._get_observations() if (self.env is not None) else {}
            smart_force, raw_smart_force, peak_force, tactile_adc_map, tactile_force_map, raw_ideal_force, tactile_ideal_force_map = self._compute_force_observation(obs)
            if self._post_reset_warmup_remaining > 0:
                self._post_reset_warmup_remaining -= 1
                for channel in list(tactile_adc_map.keys()):
                    tactile_adc_map[channel] = self._adc_zero_baseline(channel, fallback_adc=tactile_adc_map[channel])
                smart_force = 0.0
                raw_smart_force = 0.0
                raw_ideal_force = 0.0
                peak_force = 0.0
                tactile_force_map = {k: 0.0 for k in tactile_force_map.keys()}
                tactile_ideal_force_map = {k: 0.0 for k in tactile_ideal_force_map.keys()}
            self._latest_tactile_force_map = dict(tactile_force_map)

            grip_cmd = self._compute_gripper_commands(
                control_cfg,
                measured_force=smart_force,
                ideal_force=raw_ideal_force,
            )
            action = self.scenario_player.sample(self.sys_time)

            if controller_override_active:
                self._neutralize_force_mode_gripper_action(action, control_mode)
            self._apply_lift_command(action, control_cfg)
            if controller_override_active:
                self._apply_position_mode_xml_controls(action, control_mode, xml_control_values)
                joint_offsets = self._apply_gripper_topology_control(action, control_mode, grip_cmd, control_cfg)
            else:
                joint_offsets = {}
            joint_offset_named = self._named_joint_offsets(joint_offsets)
                
            for _ in range(self.control_steps):
                self.env.step(action)
                self.sys_time += self.sim_dt
                
            self.capture_frame()
            self._append_plot_and_debug(
                obs=obs,
                target=target,
                smart_force=smart_force,
                raw_smart_force=raw_smart_force,
                raw_ideal_force=raw_ideal_force,
                raw_peak_force=peak_force,
                grip_cmd=grip_cmd,
                control_cfg=control_cfg,
                joint_offset_named=joint_offset_named,
                tactile_adc_map=tactile_adc_map,
                tactile_force_map=tactile_force_map,
                tactile_ideal_force_map=tactile_ideal_force_map,
            )

            scenario_t_max = self._scenario_max_time()
            if self._scenario_should_pause(
                scenario_t_max=scenario_t_max,
                target=target,
                smart_force=smart_force,
                peak_force=peak_force,
            ):
                with self.state.lock:
                    self.state.mode = "pause"
                self.capture_frame()
                continue

            time.sleep(0.005)

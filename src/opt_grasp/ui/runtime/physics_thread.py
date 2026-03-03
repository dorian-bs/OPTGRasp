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

from opt_grasp.config.settings import ASSETS_DIR
from opt_grasp.config.settings import DATA_DIR
from opt_grasp.utils.xml_generator import generate_active_xml
from opt_grasp.envs.pinch_env import PinchTaskEnv
from opt_grasp.control.controllers import PIDController, RobustGraspMPC
from opt_grasp.config.scenarios import (
    ScenarioPlayer,
    default_camera_for_xml,
    infer_gripper_force_sign,
    infer_sensor_force_signs,
)
from opt_grasp.config.robot_profiles import infer_sensor_layout, profile_detection_report
from opt_grasp.control.topology import (
    BilateralTopology,
    SingleActuatorTopology,
    infer_gripper_topology,
)
from opt_grasp.ui.runtime.sensor_utils import (
    available_sensor_names_from_xml,
    compute_side_torque_mean,
    obs_scalar,
    pick_tactile_pair,
    sensor_force_bounds,
    sensor_measurement_bounds,
    torque_scalar,
)
from opt_grasp.ui.runtime.control_utils import (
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
        
        self.ctrl_left = None
        self.ctrl_right = None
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

    def _detect_actuator_layout(self):
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None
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
                for idx in range(nu):
                    name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                    lname = str(name or "").lower()
                    if "finger" in lname or "grip" in lname:
                        self.gripper_actuator_idx = idx
                        break
                if self.gripper_actuator_idx is None and nu == 1:
                    self.gripper_actuator_idx = 0
        except (AttributeError, TypeError, ValueError, RuntimeError):
            self.lift_actuator_idx = None
            self.gripper_actuator_idx = None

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

        for tactile_name in (self.sensor_layout.tactile_left, self.sensor_layout.tactile_right):
            if tactile_name and tactile_name in available_sensors and tactile_name not in active_config:
                active_config[tactile_name] = {"model": "N1_normal", "channel": 0}

        if not active_config:
            active_config = {
                "tactile_left_tip": {"model": "N1_normal", "channel": 0},
                "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            }

        self.active_sensor_names = list(active_config.keys())
        return has_include, active_config

    def _apply_sensor_state_buffers(self, active_config):
        tactile_channels = sorted([
            s for s in self.active_sensor_names
            if ("tactile" in str(s).lower() or "touch" in str(s).lower())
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
            else:
                self.state.tactile_data = {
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
        self.sensor_force_signs = infer_sensor_force_signs(
            xml_rel_path,
            self.active_sensor_names,
            default_sign=1.0,
        )
        self.tactile_force_sign = float(self.sensor_force_signs.get("__tactile__", 1.0))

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
        )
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
        print(
            "[Compatibility] "
            f"profile={self.compatibility_info.get('detected_profile_id') or 'none'} "
            f"resolved={self.compatibility_info.get('profile_resolved')} "
            f"camera={self.compatibility_info.get('camera_profile')} "
            f"fallback_defaults={self.compatibility_info.get('using_fallback_defaults')}"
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

    def init_controllers(self):
        """Instantiate left/right controllers from the current UI configuration."""
        with self.state.lock:
            t_type = self.state.controller_type
            limit = self.state.out_limit
            m_vel = self.state.max_vel
            kp, ki, kd = self.state.pid_kp, self.state.pid_ki, self.state.pid_kd
            H = int(self.state.mpc_horizon)
            q, r = self.state.mpc_q, self.state.mpc_r
            lf, ld = self.state.mpc_lf, self.state.mpc_ld
            target = self.state.target_force
            
        if t_type == "PID":
            self.ctrl_left = PIDController(kp, ki, kd, target, limit, m_vel)
            self.ctrl_right = PIDController(kp, ki, kd, target, limit, m_vel)
        else:
            self.ctrl_left = RobustGraspMPC(horizon=H, output_limit=limit, max_velocity=m_vel)
            self.ctrl_right = RobustGraspMPC(horizon=H, output_limit=limit, max_velocity=m_vel)
            self.ctrl_left.Q, self.ctrl_left.R = q, r
            self.ctrl_right.Q, self.ctrl_right.R = q, r
            self.ctrl_left.L_f, self.ctrl_left.L_d = lf, ld
            self.ctrl_right.L_f, self.ctrl_right.L_d = lf, ld

    def sync_controller_params(self):
        """Push live UI parameters into controllers and return a control config.

        Returns a dict consumed by the main loop so downstream helpers work from
        one consistent snapshot of control targets and topology gains.
        """
        with self.state.lock:
            ctrl_type = self.state.controller_type
            control_mode = getattr(self.state, "control_mode", "Force")
            force_command_mode = str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop")
            if force_command_mode not in {"Closed-loop", "Direct"}:
                force_command_mode = "Closed-loop"
            target = self.state.target_force
            pos_target = getattr(self.state, "position_target", 0.0)
            pos_target_left = float(getattr(self.state, "position_target_left", pos_target))
            pos_target_right = float(getattr(self.state, "position_target_right", pos_target))
            finger_target_mode = str(getattr(self.state, "finger_target_mode", "shared") or "shared").lower()
            if finger_target_mode not in {"shared", "individual"}:
                finger_target_mode = "shared"
            lift_target = float(getattr(self.state, "lift_target", -0.035))
            xml_control_values = dict(getattr(self.state, "xml_control_values", {}) or {})
            prox_w = float(getattr(self.state, "topology_prox_weight", 0.6))
            dist_w = float(getattr(self.state, "topology_dist_weight", 0.4))
            bal_gain = float(getattr(self.state, "topology_balance_gain", 0.15))
            cross_gain = float(getattr(self.state, "topology_cross_coupling", 0.10))
            self.ctrl_left.output_limit = self.state.out_limit
            self.ctrl_right.output_limit = self.state.out_limit
            self.ctrl_left.max_velocity = self.state.max_vel
            self.ctrl_right.max_velocity = self.state.max_vel
            if ctrl_type == "PID":
                self.ctrl_left.kp, self.ctrl_right.kp = self.state.pid_kp, self.state.pid_kp
                self.ctrl_left.ki, self.ctrl_right.ki = self.state.pid_ki, self.state.pid_ki
                self.ctrl_left.kd, self.ctrl_right.kd = self.state.pid_kd, self.state.pid_kd
            else:
                self.ctrl_left.Q, self.ctrl_right.Q = self.state.mpc_q, self.state.mpc_q
                self.ctrl_left.R, self.ctrl_right.R = self.state.mpc_r, self.state.mpc_r
                self.ctrl_left.L_f, self.ctrl_right.L_f = self.state.mpc_lf, self.state.mpc_lf
                self.ctrl_left.L_d, self.ctrl_right.L_d = self.state.mpc_ld, self.state.mpc_ld
            return {
                "target_force": target,
                "control_type": ctrl_type,
                "control_mode": control_mode,
                "force_command_mode": force_command_mode,
                "position_target": pos_target,
                "position_target_left": pos_target_left,
                "position_target_right": pos_target_right,
                "finger_target_mode": finger_target_mode,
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

    def _topology_joint_offsets(self, cmd_left, cmd_right, f_left, f_right, model_cfg):
        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        prox_w, dist_w = self._normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
        bal_gain = model_cfg["balance_gain"]
        cross_gain = model_cfg["cross_gain"]

        imbalance = f_left - f_right
        left_balance = -bal_gain * imbalance
        right_balance = bal_gain * imbalance

        left_cmd = cmd_left + left_balance + (cross_gain * cmd_right)
        right_cmd = cmd_right + right_balance + (cross_gain * cmd_left)

        offsets = {}
        offsets.update(
            self._distribute_side_command(
                left_cmd,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )
        offsets.update(
            self._distribute_side_command(
                right_cmd,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )

        return offsets

    def _direct_joint_offsets(self, cmd_left, cmd_right):
        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        offsets = {}
        offsets.update(
            self._distribute_side_command(
                cmd_left,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
            )
        )
        offsets.update(
            self._distribute_side_command(
                cmd_right,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
            )
        )

        return offsets

    def _compute_force_observation(self, obs):
        f_l, f_r, adc_l, adc_r = 0.0, 0.0, 0.0, 0.0
        tactile_left_key, tactile_right_key = self._pick_tactile_pair(obs)

        if tactile_left_key:
            left_scalar = self._obs_scalar(obs, tactile_left_key)
            if left_scalar is not None:
                adc_l = left_scalar
                if tactile_left_key in self.env.sensor_processors:
                    f_l = self.env.sensor_processors[tactile_left_key].infer_force(adc_l)
                else:
                    f_l = adc_l

        if tactile_right_key:
            right_scalar = self._obs_scalar(obs, tactile_right_key)
            if right_scalar is not None:
                adc_r = right_scalar
                if tactile_right_key in self.env.sensor_processors:
                    f_r = self.env.sensor_processors[tactile_right_key].infer_force(adc_r)
                else:
                    f_r = adc_r

        f_l = float(self.tactile_force_sign * f_l)
        f_r = float(self.tactile_force_sign * f_r)

        diff = abs(f_l - f_r)
        avg_f = (f_l + f_r) / 2.0

        # Smooth maximum avoids hard left/right switching when one side becomes
        # marginally larger, which can inject high-frequency jitter into MPC at
        # larger contact forces.
        smooth_eps = 0.30
        smooth_max = 0.5 * (f_l + f_r) + 0.5 * np.sqrt((f_l - f_r) ** 2 + smooth_eps ** 2)

        # Shift toward smooth_max only under meaningful imbalance; keep average
        # dominant when both sides are close.
        blend = np.clip(diff / 1.2, 0.0, 1.0)
        smart_force = (blend * smooth_max) + ((1.0 - blend) * avg_f)
        return float(f_l), float(f_r), float(adc_l), float(adc_r), float(smart_force)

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

    def _scenario_should_pause(self, scenario_t_max, target, smart_force, f_l, f_r):
        if scenario_t_max is None:
            self._scenario_settle_started_at = None
            return False

        stop_time = float(scenario_t_max) + float(max(0.0, self.scenario_stop_tail_s))
        if float(self.sys_time) <= stop_time:
            self._scenario_settle_started_at = None
            return False

        target_near_zero = abs(float(target)) <= float(self.scenario_settle_target_eps)
        measured_peak = max(abs(float(smart_force)), abs(float(f_l)), abs(float(f_r)))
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

    def _compute_gripper_commands(self, control_cfg, f_l, f_r):
        target = control_cfg["target_force"]
        ctrl_type = control_cfg["control_type"]
        control_mode = control_cfg["control_mode"]
        force_command_mode = str(control_cfg.get("force_command_mode", "Closed-loop") or "Closed-loop")
        position_target = control_cfg["position_target"]
        position_target_left = control_cfg.get("position_target_left", position_target)
        position_target_right = control_cfg.get("position_target_right", position_target)
        finger_target_mode = str(control_cfg.get("finger_target_mode", "shared") or "shared").lower()

        if control_mode == "Position":
            if finger_target_mode == "individual":
                u_l = float(self.gripper_force_sign * float(position_target_left))
                u_r = float(self.gripper_force_sign * float(position_target_right))
            else:
                u_l = float(self.gripper_force_sign * float(position_target))
                u_r = float(self.gripper_force_sign * float(position_target))
        else:
            if force_command_mode == "Direct":
                direct_cmd = float(self.gripper_force_sign * float(target))
                u_l = direct_cmd
                u_r = direct_cmd
            else:
                if ctrl_type == "PID":
                    u_l = self.ctrl_left.update(f_l, 1.0 / self.control_rate, target)
                    u_r = self.ctrl_right.update(f_r, 1.0 / self.control_rate, target)
                else:
                    horizon_targets = [target] * getattr(self.ctrl_left, "N", 4)
                    u_l = self.ctrl_left.update(f_l, 1.0 / self.control_rate, target_force=horizon_targets)
                    u_r = self.ctrl_right.update(f_r, 1.0 / self.control_rate, target_force=horizon_targets)
                u_l = float(self.gripper_force_sign * float(u_l))
                u_r = float(self.gripper_force_sign * float(u_r))
        return float(u_l), float(u_r)

    def _neutralize_force_mode_gripper_action(self, action, control_mode):
        if control_mode != "Force":
            return

        if isinstance(self.gripper_topology, BilateralTopology):
            for idx in list(self.gripper_topology.left_indices) + list(self.gripper_topology.right_indices):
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

    def _apply_gripper_topology_control(self, action, control_mode, u_l, u_r, f_l, f_r, control_cfg):
        joint_offsets = {}
        if isinstance(self.gripper_topology, BilateralTopology):
            if control_mode == "Position":
                joint_offsets = self._direct_joint_offsets(u_l, u_r)
            else:
                joint_offsets = self._topology_joint_offsets(u_l, u_r, f_l, f_r, control_cfg)
            for idx, delta in joint_offsets.items():
                if 0 <= idx < action.shape[0]:
                    action[idx] += delta
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            g_idx = int(self.gripper_topology.gripper_index)
            if 0 <= g_idx < action.shape[0]:
                grip_cmd = 0.5 * (float(u_l) + float(u_r))
                action[g_idx] = self._map_gripper_command_to_ctrl(grip_cmd, actuator_idx=g_idx)
        elif self.gripper_actuator_idx is not None and action.shape[0] > int(self.gripper_actuator_idx):
            grip_cmd = 0.5 * (float(u_l) + float(u_r))
            action[int(self.gripper_actuator_idx)] = self._map_gripper_command_to_ctrl(grip_cmd)
        return joint_offsets

    def _named_joint_offsets(self, joint_offsets):
        joint_offset_named = {}
        for idx, delta in joint_offsets.items():
            act_name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
            key = act_name if act_name else f"act_{idx}"
            joint_offset_named[key] = float(delta)
        return joint_offset_named

    def _append_plot_and_debug(self, obs, target, smart_force, adc_l, adc_r, f_l, f_r, u_l, u_r, control_cfg, joint_offset_named):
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
            self.state.plot_data["adc_left"].append(adc_l)
            self.state.plot_data["adc_right"].append(adc_r)

            for channel in self.state.tactile_channels:
                val = self._obs_scalar(obs, channel)
                self.state.tactile_data[channel].append(float(0.0 if val is None else val))

            trq_l = self._compute_side_torque_mean(obs, self.sensor_layout.torque_left)
            trq_r = self._compute_side_torque_mean(obs, self.sensor_layout.torque_right)
            self.state.plot_data["trq_left"].append(trq_l)
            self.state.plot_data["trq_right"].append(trq_r)

            for channel in self.state.torque_channels:
                val = self._torque_scalar(obs, channel)
                if val is None:
                    val = self._obs_scalar(obs, channel)
                if val is None:
                    signed_val = 0.0
                else:
                    signed_val = float(val) * float(self.sensor_force_signs.get(channel, 1.0))
                self.state.torque_data[channel].append(float(signed_val))

            self.state.debug_info = {
                "mode": str(control_mode),
                "force_command_mode": str(force_command_mode),
                "controller": str(ctrl_type),
                "target_force": float(target),
                "smart_force": float(smart_force),
                "left_force": float(f_l),
                "right_force": float(f_r),
                "cmd_left": float(u_l),
                "cmd_right": float(u_r),
                "position_target": float(position_target),
                "position_target_left": float(control_cfg.get("position_target_left", position_target)),
                "position_target_right": float(control_cfg.get("position_target_right", position_target)),
                "finger_target_mode": str(control_cfg.get("finger_target_mode", "shared")),
                "lift_target": float(control_cfg.get("lift_target", 0.0)),
                "lift_cmd": float(self.lift_cmd_state if self.lift_cmd_state is not None else 0.0),
                "lift_cmd_vel": float(self.lift_cmd_vel),
                "lift_zero_offset": float(self.lift_zero_offset),
                "gripper_force_sign": float(self.gripper_force_sign),
                "tactile_force_sign": float(self.tactile_force_sign),
                "gripper_topology": str(type(self.gripper_topology).__name__),
                "scenario_id": str(self._active_scenario_id),
                "active_torque_channels": list(self.state.torque_channels),
                "joint_offsets": joint_offset_named,
                # Compatibility summary (from `profile_detection_report` in init_env).
                "compat_profile": str(self.compatibility_info.get("detected_profile_id") or "none"),
                "compat_profile_resolved": bool(self.compatibility_info.get("profile_resolved", False)),
                "compat_camera_profile": str(self.compatibility_info.get("camera_profile") or "workspace_default"),
                "compat_fallback_defaults": bool(self.compatibility_info.get("using_fallback_defaults", True)),
            }

            self.state.plot_data["ctrl_error"].append(self.ctrl_left.last_error)
            self.state.plot_data["ctrl_total"].append(self.ctrl_left.last_output)
            self.state.plot_data["ctrl_p"].append(self.ctrl_left.last_p)
            self.state.plot_data["ctrl_i"].append(self.ctrl_left.last_i)
            self.state.plot_data["ctrl_d"].append(self.ctrl_left.last_d)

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

            target = control_cfg["target_force"]
            control_mode = control_cfg["control_mode"]
            xml_control_values = control_cfg.get("xml_control_values", {})
            obs = self.env._get_observations()
            
            f_l, f_r, adc_l, adc_r, smart_force = self._compute_force_observation(obs)
            if self._post_reset_warmup_remaining > 0:
                self._post_reset_warmup_remaining -= 1
                tactile_left_key, tactile_right_key = self._pick_tactile_pair(obs)
                adc_l = self._adc_zero_baseline(tactile_left_key, fallback_adc=adc_l)
                adc_r = self._adc_zero_baseline(tactile_right_key, fallback_adc=adc_r)
                f_l, f_r, smart_force = 0.0, 0.0, 0.0
            u_l, u_r = self._compute_gripper_commands(control_cfg, f_l, f_r)

            scripted_scenario_active = str(self._active_scenario_id or "manual_hold") != "manual_hold"
            controller_override_active = (not scripted_scenario_active) or (control_mode == "Force")
                
            action = self.scenario_player.sample(self.sys_time)
            if controller_override_active:
                self._neutralize_force_mode_gripper_action(action, control_mode)
            self._apply_lift_command(action, control_cfg)
            if controller_override_active:
                self._apply_position_mode_xml_controls(action, control_mode, xml_control_values)
                joint_offsets = self._apply_gripper_topology_control(action, control_mode, u_l, u_r, f_l, f_r, control_cfg)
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
                adc_l=adc_l,
                adc_r=adc_r,
                f_l=f_l,
                f_r=f_r,
                u_l=u_l,
                u_r=u_r,
                control_cfg=control_cfg,
                joint_offset_named=joint_offset_named,
            )

            scenario_t_max = self._scenario_max_time()
            if self._scenario_should_pause(
                scenario_t_max=scenario_t_max,
                target=target,
                smart_force=smart_force,
                f_l=f_l,
                f_r=f_r,
            ):
                with self.state.lock:
                    self.state.mode = "pause"
                self.capture_frame()
                continue

            time.sleep(0.005)

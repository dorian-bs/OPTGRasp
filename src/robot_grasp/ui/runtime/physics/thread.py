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

import logging
import time
import threading
import numpy as np
import mujoco

logger = logging.getLogger(__name__)

from robot_grasp.core.paths import ASSETS_DIR
from robot_grasp.control.feedback.pid import PIDController
from robot_grasp.control.feedback.mpc import RobustGraspMPC
from robot_grasp.benchmarks.scenarios import (
    ScenarioPlayer,
)
from robot_grasp.robots.profiles import infer_sensor_layout, profile_detection_report
from robot_grasp.robots.control_plugins import (
    plugin_detection_report,
    resolve_robot_control_plugin,
)
from robot_grasp.control.inference.topology import (
    BilateralTopology,
    MultiActuatorTopology,
    SingleActuatorTopology,
    infer_gripper_topology,
)
from robot_grasp.ui.runtime.utils.control import (
    distribute_side_command,
    normalize_pair,
)
from robot_grasp.ui.runtime.physics.mixins import (
    PhysicsThreadEnvMixin,
    PhysicsThreadLoopMixin,
    PhysicsThreadSensorMixin,
)
from robot_grasp.ui.runtime.shared import defaults as ui_defaults

class PhysicsThread(PhysicsThreadEnvMixin, PhysicsThreadSensorMixin, PhysicsThreadLoopMixin, threading.Thread):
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
        return PhysicsThreadSensorMixin._available_sensor_names_from_xml(xml_path)

    @staticmethod
    def _torque_scalar(obs, key):
        return PhysicsThreadSensorMixin._torque_scalar(obs, key)

    @staticmethod
    def _obs_scalar(obs, key):
        return PhysicsThreadSensorMixin._obs_scalar(obs, key)

    def _pick_tactile_pair(self, obs):
        return PhysicsThreadSensorMixin._pick_tactile_pair(self, obs)

    def _compute_side_torque_mean(self, obs, channels):
        return PhysicsThreadSensorMixin._compute_side_torque_mean(self, obs, channels)

    @staticmethod
    def _sensor_measurement_bounds(active_config):
        return PhysicsThreadSensorMixin._sensor_measurement_bounds(active_config)

    @staticmethod
    def _sensor_force_bounds(active_config):
        return PhysicsThreadSensorMixin._sensor_force_bounds(active_config)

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
        return PhysicsThreadEnvMixin._xml_has_include(xml_path)

    def _build_active_sensor_config(self, xml_rel_path, xml_path):
        return PhysicsThreadEnvMixin._build_active_sensor_config(self, xml_rel_path, xml_path)

    def _apply_sensor_state_buffers(self, active_config):
        return PhysicsThreadEnvMixin._apply_sensor_state_buffers(self, active_config)

    def _create_env_instance(self, has_include, active_config, xml_path, gravity_scale=ui_defaults.DEFAULT_GRAVITY_SCALE, sensor_saturation_limits_enabled=ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED):
        return PhysicsThreadEnvMixin._create_env_instance(
            self,
            has_include,
            active_config,
            xml_path,
            gravity_scale=gravity_scale,
            sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
        )

    def _refresh_sensor_signs(self, xml_rel_path):
        return PhysicsThreadEnvMixin._refresh_sensor_signs(self, xml_rel_path)

    def _init_renderer(self, render_w, render_h):
        return PhysicsThreadEnvMixin._init_renderer(self, render_w, render_h)

    def _apply_default_camera_if_needed(self, xml_rel_path, preserve_camera_on_reset):
        return PhysicsThreadEnvMixin._apply_default_camera_if_needed(self, xml_rel_path, preserve_camera_on_reset)

    def _infer_gripper_topology(self, xml_rel_path):
        return infer_gripper_topology(
            self.env.model,
            xml_rel_path=xml_rel_path,
            lift_actuator_idx=self.lift_actuator_idx,
            fallback_gripper_idx=self.gripper_actuator_idx,
            gripper_tokens=self._plugin_gripper_tokens(),
        )

    def _post_env_reset_updates(self, xml_rel_path, scenario_id):
        return PhysicsThreadEnvMixin._post_env_reset_updates(self, xml_rel_path, scenario_id)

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
            scenario_id = getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID)
            gravity_scale = float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE))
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
        has_include, active_config, sensor_saturation_limits_enabled = self._build_active_sensor_config(xml_rel_path, xml_path)
        self._apply_sensor_state_buffers(active_config)
        self._create_env_instance(
            has_include,
            active_config,
            xml_path,
            gravity_scale=gravity_scale,
            sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
        )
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
            lf = float(np.clip(float(self.state.mpc_lf), ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
            ld = float(np.clip(float(self.state.mpc_ld), ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
            self.state.mpc_lf = lf
            self.state.mpc_ld = ld
            target = self.state.target_force
            
        if t_type == "PID":
            self.ctrl = PIDController(kp, ki, kd, target, limit, m_vel)
        else:
            self.ctrl = RobustGraspMPC(horizon=H, output_limit=limit, max_velocity=m_vel)
            self.ctrl.Q, self.ctrl.R = q, r
            self.ctrl.L_f, self.ctrl.L_d = lf, ld

        self._direct_open_loop_output = 0.0
        self._direct_open_loop_target_met = False
        self._direct_open_loop_feedback_force = 0.0
        self._effective_force_output_limit_value = float(max(1e-6, abs(float(getattr(self.ctrl, "output_limit", ui_defaults.DEFAULT_OUT_LIMIT)))))

    def sync_controller_params(self):
        """Push live UI parameters into controllers and return a control config.

        Returns a dict consumed by the main loop so downstream helpers work from
        one consistent snapshot of control targets and topology gains.
        """
        with self.state.lock:
            ctrl_type = self.state.controller_type
            control_mode = getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE)
            force_command_mode = str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
            if force_command_mode not in ui_defaults.FORCE_COMMAND_MODES:
                force_command_mode = ui_defaults.DEFAULT_FORCE_COMMAND_MODE
            target = self.state.target_force
            pos_target = getattr(self.state, "position_target", ui_defaults.DEFAULT_POSITION_TARGET)
            lift_target = float(getattr(self.state, "lift_target", ui_defaults.DEFAULT_LIFT_TARGET))
            xml_control_values = dict(getattr(self.state, "xml_control_values", {}) or {})
            prox_w = float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT))
            dist_w = float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT))
            bal_gain = float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN))
            cross_gain = float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING))
            self.ctrl.output_limit = self.state.out_limit
            self.ctrl.max_velocity = self.state.max_vel
            if ctrl_type == "PID":
                self.ctrl.kp = self.state.pid_kp
                self.ctrl.ki = self.state.pid_ki
                self.ctrl.kd = self.state.pid_kd
            else:
                self.state.mpc_lf = float(np.clip(float(self.state.mpc_lf), ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
                self.state.mpc_ld = float(np.clip(float(self.state.mpc_ld), ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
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
        return PhysicsThreadSensorMixin._active_tactile_channels(self, obs)

    def _tactile_force_from_adc(self, channel, adc_value):
        return PhysicsThreadSensorMixin._tactile_force_from_adc(self, channel, adc_value)

    def _raw_sensor_scalar(self, sensor_name):
        return PhysicsThreadSensorMixin._raw_sensor_scalar(self, sensor_name)

    def _ideal_tactile_force(self, channel):
        return PhysicsThreadSensorMixin._ideal_tactile_force(self, channel)

    @staticmethod
    def _aggregate_tactile_force(force_values):
        return PhysicsThreadSensorMixin._aggregate_tactile_force(force_values)

    def _compute_force_observation(self, obs):
        return PhysicsThreadSensorMixin._compute_force_observation(self, obs)

    def _stabilize_smart_force(self, raw_force, peak_force):
        return PhysicsThreadSensorMixin._stabilize_smart_force(self, raw_force, peak_force)

    def _adc_zero_baseline(self, sensor_key, fallback_adc=0.0):
        return PhysicsThreadSensorMixin._adc_zero_baseline(self, sensor_key, fallback_adc=fallback_adc)

    def _snapshot_env_state(self):
        return PhysicsThreadLoopMixin._snapshot_env_state(self)

    def _restore_env_state(self, snap):
        return PhysicsThreadLoopMixin._restore_env_state(self, snap)

    def capture_frame(self):
        return PhysicsThreadLoopMixin.capture_frame(self)

    def _wait_for_xml_selection(self):
        return PhysicsThreadLoopMixin._wait_for_xml_selection(self)

    def _loop_state_snapshot(self):
        return PhysicsThreadLoopMixin._loop_state_snapshot(self)

    def _camera_signature(self):
        return PhysicsThreadLoopMixin._camera_signature(self)

    def _refresh_paused_frame_if_needed(self):
        return PhysicsThreadLoopMixin._refresh_paused_frame_if_needed(self)

    def _sync_scenario_if_needed(self, scenario_id, xml_rel_path):
        return PhysicsThreadLoopMixin._sync_scenario_if_needed(self, scenario_id, xml_rel_path)

    def _scenario_should_pause(self, scenario_t_max, target, smart_force, peak_force):
        return PhysicsThreadLoopMixin._scenario_should_pause(self, scenario_t_max, target, smart_force, peak_force)

    def _sync_target_force_from_scenario(self):
        return PhysicsThreadLoopMixin._sync_target_force_from_scenario(self)

    def _scenario_max_time(self):
        return PhysicsThreadLoopMixin._scenario_max_time(self)

    def _compute_gripper_commands(self, control_cfg, measured_force, ideal_force=None):
        target = control_cfg["target_force"]
        ctrl_type = control_cfg["control_type"]
        control_mode = control_cfg["control_mode"]
        force_command_mode = str(control_cfg.get("force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
        position_target = control_cfg["position_target"]

        if control_mode == "Position":
            grip_cmd = float(position_target)
            grip_cmd = float(self.gripper_force_sign * float(grip_cmd))
            self._direct_open_loop_output = 0.0
            self._direct_open_loop_target_met = False
            self._direct_open_loop_feedback_force = 0.0
            self._effective_force_output_limit_value = 0.0
        else:
            base_limit = float(getattr(self.ctrl, "output_limit", control_cfg.get("out_limit", ui_defaults.DEFAULT_OUT_LIMIT)))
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
                        max_velocity=float(getattr(self.ctrl, "max_velocity", ui_defaults.DEFAULT_MAX_VEL)),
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
                    horizon_targets = [target] * getattr(self.ctrl, "N", ui_defaults.DEFAULT_MPC_HORIZON)
                    grip_cmd = self.ctrl.update(measured_force, 1.0 / self.control_rate, target_force=horizon_targets)
                grip_cmd = float(self.gripper_force_sign * float(grip_cmd))
                self._direct_open_loop_output = float(grip_cmd) * float(self.gripper_force_sign)
                self._direct_open_loop_target_met = False
                self._direct_open_loop_feedback_force = 0.0
        return float(grip_cmd)

    def _controlled_gripper_indices(self):
        indices = []
        if isinstance(self.gripper_topology, BilateralTopology):
            indices.extend(int(i) for i in self.gripper_topology.left_indices)
            indices.extend(int(i) for i in self.gripper_topology.right_indices)
            indices.extend(int(i) for i in self.additional_gripper_indices)
        elif isinstance(self.gripper_topology, MultiActuatorTopology):
            indices.extend(int(i) for i in self.gripper_topology.actuator_indices)
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            indices.append(int(self.gripper_topology.gripper_index))
        elif self.gripper_actuator_idx is not None:
            indices.append(int(self.gripper_actuator_idx))

        unique = []
        seen = set()
        for idx in indices:
            if idx in seen:
                continue
            seen.add(idx)
            unique.append(idx)
        return unique

    def _neutralize_force_mode_gripper_action(self, action, control_mode):
        if control_mode != "Force":
            return
        for idx in self._controlled_gripper_indices():
            if 0 <= int(idx) < action.shape[0]:
                action[int(idx)] = 0.0

    def _apply_lift_command(self, action, control_cfg):
        if self.lift_actuator_idx is None or action.shape[0] <= int(self.lift_actuator_idx):
            return

        lift_idx = int(self.lift_actuator_idx)
        if self._active_scenario_id == ui_defaults.DEFAULT_SCENARIO_ID:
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

        blocked_indices = set(self._controlled_gripper_indices())
        if self.lift_actuator_idx is not None:
            blocked_indices.add(int(self.lift_actuator_idx))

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
        return PhysicsThreadLoopMixin._append_plot_and_debug(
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
        )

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
            control_mode = str(control_cfg.get("control_mode", ui_defaults.DEFAULT_CONTROL_MODE) or ui_defaults.DEFAULT_CONTROL_MODE)
            xml_control_values = dict(control_cfg.get("xml_control_values", {}) or {})
            controller_override_active = control_mode in ui_defaults.CONTROL_MODES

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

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

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.robotics.control.pid import PIDController
from robot_grasp.robotics.control.mpc import RobustGraspMPC
from robot_grasp.config.scenarios import (
    ScenarioPlayer,
)
from robot_grasp.robotics.robots.profiles import infer_sensor_layout, profile_detection_report
from robot_grasp.robotics.robots.control_plugins import (
    plugin_detection_report,
    resolve_robot_control_plugin,
)
from robot_grasp.ui.runtime.physics.mixins import (
    PhysicsThreadActuationMixin,
    PhysicsThreadEnvMixin,
    PhysicsThreadLoopMixin,
    PhysicsThreadSensorMixin,
)
from robot_grasp.ui.runtime.shared import defaults as ui_defaults

class PhysicsThread(
    PhysicsThreadActuationMixin,
    PhysicsThreadEnvMixin,
    PhysicsThreadSensorMixin,
    PhysicsThreadLoopMixin,
    threading.Thread,
):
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
            "tactile_left_tip":  {"model": "N1", "channel": 0},
            "tactile_right_tip": {"model": "N1", "channel": 0},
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
        has_include, active_config, sensor_saturation_limits_enabled = self._resolve_active_sensor_config(xml_rel_path, xml_path)
        self._apply_sensor_state_buffers(active_config)
        self._create_env_instance(
            has_include,
            active_config,
            xml_path,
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
            self.ctrl.nominal_observer_lf = float(lf)
            self.ctrl.nominal_observer_ld = float(ld)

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
                self.ctrl.nominal_observer_lf = float(self.state.mpc_lf)
                self.ctrl.nominal_observer_ld = float(self.state.mpc_ld)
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
            (
                smart_force,
                raw_smart_force,
                peak_force,
                tactile_adc_map,
                tactile_force_map,
                raw_ideal_force,
                tactile_ideal_force_map,
                sensor_signal_summaries,
            ) = self._compute_force_observation(obs)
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
                sensor_signal_summaries = {}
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
                sensor_signal_summaries=sensor_signal_summaries,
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

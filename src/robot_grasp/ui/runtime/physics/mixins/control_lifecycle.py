"""Controller lifecycle mixin for the UI physics runtime."""

import numpy as np

from robot_grasp.robotics.control.mpc import RobustGraspMPC
from robot_grasp.robotics.control.pid import PIDController
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class PhysicsThreadControlLifecycleMixin:
    def init_controllers(self):
        """Instantiate the active controller from current UI configuration."""
        with self.state.lock:
            t_type = self.state.controller_type
            limit = self.state.out_limit
            m_vel = self.state.max_vel
            kp, ki, kd = self.state.pid_kp, self.state.pid_ki, self.state.pid_kd
            horizon = int(self.state.mpc_horizon)
            q, r = self.state.mpc_q, self.state.mpc_r
            lf = float(np.clip(float(self.state.mpc_lf), ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
            ld = float(np.clip(float(self.state.mpc_ld), ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
            self.state.mpc_lf = lf
            self.state.mpc_ld = ld
            target = self.state.target_force

        if t_type == "PID":
            self.ctrl = PIDController(kp, ki, kd, target, limit, m_vel)
        else:
            self.ctrl = RobustGraspMPC(horizon=horizon, output_limit=limit, max_velocity=m_vel)
            self.ctrl.Q, self.ctrl.R = q, r
            self.ctrl.L_f, self.ctrl.L_d = lf, ld
            self.ctrl.nominal_observer_lf = float(lf)
            self.ctrl.nominal_observer_ld = float(ld)

        self._reset_direct_open_loop_state()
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
            input_filter_enabled = bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            input_filter_alpha = float(np.clip(
                float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX,
            ))
            self.ctrl.output_limit = self.state.out_limit
            self.ctrl.max_velocity = self.state.max_vel
            self._smart_force_filter_enabled = bool(input_filter_enabled)
            self._smart_force_alpha = float(input_filter_alpha)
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

    def _apply_pending_reset(self, mode, reset_flag):
        if not reset_flag:
            return mode

        self.init_env()
        self.init_controllers()
        self.capture_frame()
        with self.state.lock:
            self.state.reset_flag = False
            return self.state.mode

    def _maybe_refresh_controller(self, curr_ctrl, last_ctrl_type):
        if curr_ctrl != last_ctrl_type:
            self.init_controllers()
            return curr_ctrl

        if curr_ctrl == "MPC" and hasattr(self, "ctrl") and self.ctrl is not None:
            with self.state.lock:
                requested_horizon = int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON))
            requested_horizon = int(np.clip(requested_horizon, ui_defaults.MPC_HORIZON_MIN, ui_defaults.MPC_HORIZON_MAX))
            active_horizon = int(getattr(self.ctrl, "N", requested_horizon))
            if active_horizon != requested_horizon:
                self.init_controllers()
                return curr_ctrl

        return last_ctrl_type

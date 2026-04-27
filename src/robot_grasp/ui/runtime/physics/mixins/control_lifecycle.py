"""Runtime module for robot_grasp.ui.runtime.physics.mixins.control_lifecycle.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.robotics.control.mpc.RobustGraspMPC`
    - `robot_grasp.robotics.control.pid.PIDController`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


from contextlib import nullcontext

import numpy as np

from robot_grasp.robotics.control.mpc import RobustGraspMPC
from robot_grasp.robotics.control.pid import PIDController
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class PhysicsThreadControlLifecycleMixin:
    """Manage controller creation, parameter synchronization, and type switching."""
    def _invalidate_optimization_control_cfg_cache(self):
        self._optimization_control_cfg_cache = None

    def init_controllers(self):
        """Instantiate the active controller from current UI configuration."""
        ctrl_lock = getattr(self, "_controller_lock", None)
        lock_ctx = ctrl_lock if ctrl_lock is not None else nullcontext()
        with self.state.lock:
            t_type = self.state.controller_type
            limit = self.state.out_limit
            m_vel = self.state.max_vel
            kp, ki, kd = self.state.pid_kp, self.state.pid_ki, self.state.pid_kd
            horizon = int(self.state.mpc_horizon)
            q, r = self.state.mpc_q, self.state.mpc_r
            lf = float(np.clip(float(self.state.mpc_lf), ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
            ld = float(np.clip(float(self.state.mpc_ld), ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
            pre_contact_velocity_scale = float(np.clip(
                float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN,
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX,
            ))
            self.state.mpc_lf = lf
            self.state.mpc_ld = ld
            target = self.state.target_force
            sampling_rate_hz = float(np.clip(
                float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ,
            ))
            input_filter_enabled = bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            input_filter_method = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                )
            )
            input_filter_alpha = float(np.clip(
                float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX,
            ))
            input_filter_beta = float(np.clip(
                float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_BETA_MIN", 0.0),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_BETA_MAX", 1.0),
            ))
            input_filter_gamma = float(np.clip(
                float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_GAMMA_MIN", 0.0),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_GAMMA_MAX", 1.0),
            ))
            self.state.controller_sampling_rate_hz = sampling_rate_hz
            self.state.pre_contact_velocity_scale = pre_contact_velocity_scale
            optimization_running = bool(getattr(self.state, "optimization_running", False))

        with lock_ctx:
            self.controller_rate_hz = float(sampling_rate_hz)
            if hasattr(self, "_refresh_control_batch_steps"):
                self._refresh_control_batch_steps()

            if t_type == "PID":
                self.ctrl = PIDController(kp, ki, kd, target, limit, m_vel)
            else:
                self.ctrl = RobustGraspMPC(horizon=horizon, output_limit=limit, max_velocity=m_vel)
                self.ctrl.Q, self.ctrl.R = q, r
                self.ctrl.L_f, self.ctrl.L_d = lf, ld
                self.ctrl.nominal_observer_lf = float(lf)
                self.ctrl.nominal_observer_ld = float(ld)
                if hasattr(self.ctrl, "configure_for_optimization"):
                    self.ctrl.configure_for_optimization(optimization_running)

            if self.ctrl is not None and hasattr(self.ctrl, "pre_contact_velocity_scale"):
                self.ctrl.pre_contact_velocity_scale = float(pre_contact_velocity_scale)
                if hasattr(self.ctrl, "nominal_pre_contact_velocity_scale"):
                    self.ctrl.nominal_pre_contact_velocity_scale = float(pre_contact_velocity_scale)
                if hasattr(self.ctrl, "_sync_intent_policy"):
                    self.ctrl._sync_intent_policy()

        self._reset_direct_open_loop_state()
        self._effective_force_output_limit_value = float(max(1e-6, abs(float(getattr(self.ctrl, "output_limit", ui_defaults.DEFAULT_OUT_LIMIT)))))
        self._smart_force_filter_enabled = bool(input_filter_enabled)
        self._smart_force_filter_method = str(input_filter_method)
        self._smart_force_alpha = float(input_filter_alpha)
        self._smart_force_beta = float(input_filter_beta)
        self._smart_force_gamma = float(input_filter_gamma)
        self._invalidate_optimization_control_cfg_cache()
        if hasattr(self, "_controller_period_s"):
            try:
                controller_period = float(self._controller_period_s())
                self._controller_last_dt_s = float(controller_period)
                self._controller_update_stride_current = 1
                if hasattr(self, "_reset_controller_step_scheduler"):
                    self._reset_controller_step_scheduler()
            except (TypeError, ValueError):
                if hasattr(self, "_reset_controller_step_scheduler"):
                    self._reset_controller_step_scheduler()

    def sync_controller_params(self):
        """Push live UI parameters into controllers and return a control config.

        Returns a dict consumed by the main loop so downstream helpers work from
        one consistent snapshot of control targets and topology gains.
        """
        ctrl_lock = getattr(self, "_controller_lock", None)
        lock_ctx = ctrl_lock if ctrl_lock is not None else nullcontext()
        with self.state.lock:
            optimization_running = bool(getattr(self.state, "optimization_running", False))
            ctrl_type = self.state.controller_type
            control_mode = getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE)
            force_command_mode = str(
                ui_defaults.canonical_force_command_mode(
                    getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
                )
            )
            self.state.force_command_mode = force_command_mode
            target = float(self.state.target_force)
            pos_target = getattr(self.state, "position_target", ui_defaults.DEFAULT_POSITION_TARGET)
            lift_target = float(getattr(self.state, "lift_target", ui_defaults.DEFAULT_LIFT_TARGET))
            xml_control_values = dict(getattr(self.state, "xml_control_values", {}) or {})
            prox_w = float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT))
            dist_w = float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT))
            bal_gain = float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN))
            cross_gain = float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING))

            cached_cfg = dict(getattr(self, "_optimization_control_cfg_cache", {}) or {})
            if optimization_running and cached_cfg and str(cached_cfg.get("control_type", "")) == str(ctrl_type):
                cached_cfg["target_force"] = float(target)
                cached_cfg["control_mode"] = control_mode
                cached_cfg["force_command_mode"] = force_command_mode
                cached_cfg["position_target"] = pos_target
                cached_cfg["lift_target"] = lift_target
                cached_cfg["xml_control_values"] = xml_control_values
                cached_cfg["prox_weight"] = float(prox_w)
                cached_cfg["dist_weight"] = float(dist_w)
                cached_cfg["balance_gain"] = float(bal_gain)
                cached_cfg["cross_gain"] = float(cross_gain)
                cached_cfg["controller_sampling_rate_hz"] = float(
                    cached_cfg.get("controller_sampling_rate_hz", getattr(self, "controller_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ))
                )
                cached_cfg["pre_contact_velocity_scale"] = float(
                    getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)
                )
                return cached_cfg

            input_filter_enabled = bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            input_filter_method = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                )
            )
            input_filter_alpha = float(np.clip(
                float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX,
            ))
            input_filter_beta = float(np.clip(
                float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_BETA_MIN", 0.0),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_BETA_MAX", 1.0),
            ))
            input_filter_gamma = float(np.clip(
                float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_GAMMA_MIN", 0.0),
                getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_GAMMA_MAX", 1.0),
            ))
            out_limit = float(self.state.out_limit)
            max_vel = float(self.state.max_vel)
            pid_kp = float(self.state.pid_kp)
            pid_ki = float(self.state.pid_ki)
            pid_kd = float(self.state.pid_kd)
            mpc_q = float(self.state.mpc_q)
            mpc_r = float(self.state.mpc_r)
            mpc_lf = float(np.clip(float(self.state.mpc_lf), ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
            mpc_ld = float(np.clip(float(self.state.mpc_ld), ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
            pre_contact_velocity_scale = float(np.clip(
                float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN,
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX,
            ))
            sampling_rate_hz = float(np.clip(
                float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ,
            ))
            self.state.controller_sampling_rate_hz = sampling_rate_hz
            self.state.mpc_lf = mpc_lf
            self.state.mpc_ld = mpc_ld
            self.state.pre_contact_velocity_scale = pre_contact_velocity_scale

        with lock_ctx:
            self.controller_rate_hz = float(sampling_rate_hz)
            if hasattr(self, "_refresh_control_batch_steps"):
                self._refresh_control_batch_steps()
            self._smart_force_filter_enabled = bool(input_filter_enabled)
            self._smart_force_filter_method = str(input_filter_method)
            self._smart_force_alpha = float(input_filter_alpha)
            self._smart_force_beta = float(input_filter_beta)
            self._smart_force_gamma = float(input_filter_gamma)
            if self.ctrl is not None:
                self.ctrl.output_limit = out_limit
                self.ctrl.max_velocity = max_vel
                if ctrl_type == "PID":
                    self.ctrl.kp = pid_kp
                    self.ctrl.ki = pid_ki
                    self.ctrl.kd = pid_kd
                else:
                    self.ctrl.Q = mpc_q
                    self.ctrl.R = mpc_r
                    self.ctrl.L_f = mpc_lf
                    self.ctrl.L_d = mpc_ld
                    self.ctrl.nominal_observer_lf = float(mpc_lf)
                    self.ctrl.nominal_observer_ld = float(mpc_ld)
                    if hasattr(self.ctrl, "configure_for_optimization"):
                        self.ctrl.configure_for_optimization(optimization_running)
                if hasattr(self.ctrl, "pre_contact_velocity_scale"):
                    self.ctrl.pre_contact_velocity_scale = float(pre_contact_velocity_scale)
                if hasattr(self.ctrl, "nominal_pre_contact_velocity_scale"):
                    self.ctrl.nominal_pre_contact_velocity_scale = float(pre_contact_velocity_scale)
                if hasattr(self.ctrl, "_sync_intent_policy"):
                    self.ctrl._sync_intent_policy()
            control_cfg = {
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
                "controller_sampling_rate_hz": sampling_rate_hz,
                "pre_contact_velocity_scale": pre_contact_velocity_scale,
            }
            self._optimization_control_cfg_cache = dict(control_cfg)
            return control_cfg

    def _apply_pending_reset(self, mode, reset_flag):
        if not reset_flag:
            return mode

        self.init_env()
        self.init_controllers()
        # Seed MPC observer from current physics force so the first QP solve
        # sees consistent initial conditions (prevents homotopy infeasibility).
        if hasattr(self, "ctrl") and self.ctrl is not None and hasattr(self.ctrl, "seed_observer_state"):
            current_force = 0.0
            if hasattr(self, "_get_current_contact_force"):
                try:
                    current_force = float(self._get_current_contact_force())
                except (TypeError, ValueError, AttributeError):
                    pass
            self.ctrl.seed_observer_state(current_force)
        if hasattr(self, "_reset_runtime_perf_window"):
            self._reset_runtime_perf_window()
        self.capture_frame()
        with self.state.lock:
            self.state.reset_flag = False
            next_mode = self.state.mode

        reset_event = getattr(self.state, "optimization_runtime_reset_event", None)
        if reset_event is not None:
            try:
                reset_event.set()
            except Exception:  # safety-net: optimization reset event may be torn down
                pass
        return next_mode

    def _maybe_refresh_controller(self, curr_ctrl, last_ctrl_type):
        if curr_ctrl != last_ctrl_type:
            self.init_controllers()
            self._seed_controller_observer()
            return curr_ctrl

        if curr_ctrl == "MPC" and hasattr(self, "ctrl") and self.ctrl is not None:
            with self.state.lock:
                requested_horizon = int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON))
            requested_horizon = int(np.clip(requested_horizon, ui_defaults.MPC_HORIZON_MIN, ui_defaults.MPC_HORIZON_MAX))
            active_horizon = int(getattr(self.ctrl, "N", requested_horizon))
            if active_horizon != requested_horizon:
                self.init_controllers()
                self._seed_controller_observer()
                return curr_ctrl

        return last_ctrl_type

    def _seed_controller_observer(self) -> None:
        """Seed MPC observer from current physics force after a controller rebuild."""
        if not (hasattr(self, "ctrl") and self.ctrl is not None and hasattr(self.ctrl, "seed_observer_state")):
            return
        current_force = 0.0
        if hasattr(self, "_get_current_contact_force"):
            try:
                current_force = float(self._get_current_contact_force())
            except (TypeError, ValueError, AttributeError):
                pass
        self.ctrl.seed_observer_state(current_force)

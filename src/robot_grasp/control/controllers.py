"""Controller implementations used by force/position control modes.

This module currently provides:
- `PIDController`: practical PID with anti-windup and slew/output limits,
- `RobustGraspMPC`: nonlinear MPC with offset/disturbance compensation.

Both controllers expose a common `update(...)` style entrypoint that returns
the next actuator-space command offset for the active control loop tick.
"""

import numpy as np
import cvxpy as cp
import casadi as ca
from robot_grasp.control.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)


class PIDController:
    """
    A standard PID controller with integral anti-windup clamping,
    output saturation (position limits), and slew-rate limiting (velocity limits).
    Used for realistic Admittance/Hybrid Force-Position control.
    """
    def __init__(self, kp, ki, kd, setpoint,
                 output_limit=0.5,     # Maximum total position offset allowed (radians)
                 max_velocity=2.0,     # Maximum change in position per second (rad/s)
                 integral_output_limit=None):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.setpoint = setpoint
        
        # Real-world constraints
        self.output_limit = output_limit
        self.max_velocity = max_velocity
        # Maximum absolute contribution of integral term (I component) to controller output.
        # Defaults to output_limit for backward-compatible behavior.
        self.integral_output_limit = (
            output_limit if integral_output_limit is None else abs(float(integral_output_limit))
        )
        
        self.integral = 0.0
        self.prev_error = 0.0
        
        # Track components for logging
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_error = 0.0
        self.last_output = 0.0

        self.filtered_measurement = 0.0
        self.filtered_setpoint = setpoint
        self.contact_state = False

        self.contact_on_threshold = 0.08
        self.contact_off_threshold = 0.04
        self.measurement_alpha = 0.25
        self.contact_kp_scale = 0.35
        self.contact_velocity_scale = 0.35
        self.contact_setpoint_rate = 4.0
        self.contact_error_deadband = 0.03

        self.pre_contact_force_threshold = 0.05
        self.pre_contact_force_scale = 2.0
        self.pre_contact_velocity_scale = 1.0

        self.release_target_threshold = -1e-6
        self.release_contact_threshold = 0.10
        self.release_contact_velocity_scale = 0.35
        self.release_contact_hysteresis = 0.02
        self.release_transition_ramp_time = 0.15
        self.release_hold_nonnegative = True
        self.release_full_scale_force = 2.0
        self.release_base_open = 0.20
        self.release_extra_open = 0.50
        self.release_curve_gain = 2.5

        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())

    def _sync_intent_policy(self):
        cfg = self.intent_policy.config
        cfg.pre_contact_force_threshold = float(self.pre_contact_force_threshold)
        cfg.pre_contact_force_scale = float(self.pre_contact_force_scale)
        cfg.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

        cfg.release_target_threshold = float(self.release_target_threshold)
        cfg.release_contact_threshold = float(self.release_contact_threshold)
        cfg.release_contact_velocity_scale = float(self.release_contact_velocity_scale)
        cfg.release_contact_hysteresis = float(self.release_contact_hysteresis)
        cfg.release_transition_ramp_time = float(self.release_transition_ramp_time)
        cfg.release_hold_nonnegative = bool(self.release_hold_nonnegative)
        cfg.release_full_scale_force = float(self.release_full_scale_force)
        cfg.release_base_open = float(self.release_base_open)
        cfg.release_extra_open = float(self.release_extra_open)
        cfg.release_curve_gain = float(self.release_curve_gain)

    def update(self, measurement, dt, target_force=None):
        """Computes the next PID command from force measurement and timestep.

        Args:
            measurement: Current measured force signal.
            dt: Loop timestep in seconds.
            target_force: Optional scalar or sequence target. If a sequence is
                provided, the first element is used for PID.

        Returns:
            Saturated and slew-limited command increment.
        """
        if dt <= 0.0:
            return self.last_output
            
        if target_force is not None:
            # If standardizing API to support tracking horizons, PID only cares about the immediate target
            if isinstance(target_force, (list, np.ndarray)):
                self.setpoint = target_force[0]
            else:
                self.setpoint = target_force

        self._sync_intent_policy()
        target_f0 = float(self.setpoint)
        current_force = max(0.0, float(measurement))
        phase = self.intent_policy.select_phase(current_force, target_f0)
        release_threshold = float(self.release_target_threshold)
        if phase == ForceControlPhase.RELEASE or (
            phase == ForceControlPhase.PRECONTACT and target_f0 < release_threshold
        ):
            if phase == ForceControlPhase.RELEASE:
                command_du, new_output, _ = self.intent_policy.release_command(
                    last_output=self.last_output,
                    current_force=current_force,
                    target_f0=target_f0,
                    dt=dt,
                    output_limit=self.output_limit,
                    max_velocity=self.max_velocity,
                )
            else:
                command_du, new_output = self.intent_policy.precontact_command(
                    last_output=self.last_output,
                    target_f0=target_f0,
                    dt=dt,
                    output_limit=self.output_limit,
                    max_velocity=self.max_velocity,
                )

            self.integral *= 0.5
            self.prev_error = 0.0
            self.last_error = float(target_f0 - current_force)
            self.last_p = float(command_du)
            self.last_i = float(self.ki * self.integral)
            self.last_d = 0.0
            self.last_output = float(new_output)
            return self.last_output

        meas = float(measurement)
        self.filtered_measurement = (
            self.measurement_alpha * meas
            + (1.0 - self.measurement_alpha) * self.filtered_measurement
        )

        if self.contact_state:
            if self.filtered_measurement < self.contact_off_threshold:
                self.contact_state = False
        else:
            if self.filtered_measurement > self.contact_on_threshold:
                self.contact_state = True

        desired_setpoint = float(self.setpoint)
        if self.contact_state:
            max_sp_step = self.contact_setpoint_rate * dt
            sp_delta = desired_setpoint - self.filtered_setpoint
            sp_delta = float(np.clip(sp_delta, -max_sp_step, max_sp_step))
            self.filtered_setpoint = self.filtered_setpoint + sp_delta
        else:
            self.filtered_setpoint = desired_setpoint

        error = self.filtered_setpoint - self.filtered_measurement
        if self.contact_state and abs(error) < self.contact_error_deadband:
            error = 0.0

        kp_eff = self.kp * (self.contact_kp_scale if self.contact_state else 1.0)
        
        # 1. Proportional
        p = kp_eff * error
        
        # 2. Integral (with explicit I-component saturation + anti-windup back-calculation)
        self.integral += error * dt
        self.integral = max(0.0, float(self.integral))
        i = self.ki * self.integral
        i = float(np.clip(i, -self.integral_output_limit, self.integral_output_limit))

        # Keep integrator state consistent with saturated I term to prevent windup.
        if abs(self.ki) > 1e-12:
            self.integral = max(0.0, float(i / self.ki))
        
        # 3. Derivative (Filtered slightly by dt to prevent massive noise spikes)
        raw_d = (error - self.prev_error) / dt
        # Apply simple low-pass filter (EMA) to derivative to mitigate noise spikes
        alpha = 0.5
        filtered_d = alpha * raw_d + (1 - alpha) * (self.last_d / self.kd if self.kd > 0 else 0)
        
        d = self.kd * filtered_d
        self.prev_error = error
        
        # 4. Calculate raw desired output
        desired_output = p + i + d
        
        # ==========================================
        # 5. APPLY REAL-WORLD CONSTRAINTS
        # ==========================================
        
        # Constraint A: Slew-Rate Limiting (Velocity Limit)
        # The motor cannot instantly jump to the desired output. It must move over time.
        velocity_scale = self.contact_velocity_scale if self.contact_state else 1.0
        max_change = (self.max_velocity * velocity_scale) * dt
        desired_change = desired_output - self.last_output
        
        # Clip the change so it doesn't exceed what the motor can physically do in 'dt' seconds
        actual_change = np.clip(desired_change, -max_change, max_change)
        output = self.last_output + actual_change
        
        # Constraint B: Output Saturation (Position Limit)
        # The PID shouldn't command the motor to bend 90 degrees just to fix a tiny force error.
        output = np.clip(output, -self.output_limit, self.output_limit)
        
        # ==========================================
        
        # Update logging components
        self.last_p = p
        self.last_i = i
        self.last_d = d
        self.last_error = error
        self.last_output = output
        
        return self.last_output

class RobustGraspMPC:
    """
    Offset-Free Tracking Nonlinear Model Predictive Controller using CasADi.
    Includes an extended state observer for offset estimation and steady-state 
    target calculations for zero-steady-state error tracking.
    """
    def __init__(self, block_mass=0.01, friction_coeff=1.0, dt=0.02, horizon=4, 
                 safety_margin=1.5, output_limit=0.5, max_velocity=2.0):
        import casadi as ca
        import numpy as np
        
        self.m = block_mass
        self.mu = friction_coeff
        self.dt = dt
        self.N = horizon
        self.safety_margin = safety_margin
        
        self.output_limit = output_limit
        self.max_velocity = max_velocity
        
        # System parameters (stiffness model F_{k+1} = F_k + (k0 + k1*F_k)*du)
        self.k0 = 800.0   
        self.k1 = 100.0   
        
        # Tuning weights
        self.Q = 1.0  # State tracking penalty
        self.R = 1.0    # Input slew penalty
        
        # Observer gains
        self.L_f = 0.3  # Gain for state update
        self.L_d = 0.2  # Gain for disturbance update

        
        # State estimates
        self.F_est = 0.0
        self.d_est = 0.0
        
        # Logging and memory
        self.last_output = 0.0
        self.last_error = 0.0
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_total = 0.0
        self.last_dU = None
        self.was_releasing = False

        # Phase-policy configuration for modular force intent handling.
        self.pre_contact_force_threshold = 0.05
        self.pre_contact_force_scale = 2.0
        self.pre_contact_velocity_scale = 1.0

        self.release_target_threshold = -1e-6
        self.release_contact_threshold = 0.10
        self.release_contact_velocity_scale = 0.35
        self.release_contact_hysteresis = 0.02
        self.release_transition_ramp_time = 0.15
        self.release_hold_nonnegative = True
        self.release_full_scale_force = 2.0
        self.release_base_open = 0.20
        self.release_extra_open = 0.50
        self.release_curve_gain = 2.5

        self.low_force_target_threshold = 0.10
        self.low_force_velocity_scale = 0.25
        self.observer_windup_target_threshold = 0.10
        self.observer_windup_force_threshold = 0.10

        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())
        
        self.opti = ca.Opti()
        
        # Variables
        self.dU = self.opti.variable(self.N)
        self.F_pred = self.opti.variable(self.N + 1)
        
        # Parameters
        self.f_curr_p = self.opti.parameter()
        self.d_est_p = self.opti.parameter()
        self.f_ref_p = self.opti.parameter(self.N)
        self.u_curr_p = self.opti.parameter()
        self.max_du_p = self.opti.parameter()
        self.min_f_p = self.opti.parameter(self.N)
        
        cost = 0.0
        self.opti.subject_to(self.F_pred[0] == self.f_curr_p)
        
        U_k = self.u_curr_p
        
        for k in range(self.N):
            # Dynamic model with estimated disturbance
            stiffness = self.k0 + self.k1 * self.F_pred[k]
            f_next = self.F_pred[k] + stiffness * self.dU[k] + self.d_est_p
            
            self.opti.subject_to(self.F_pred[k+1] == f_next)
            
            # Steady-state target calculation for this step's reference
            stiffness_ref = self.k0 + self.k1 * self.f_ref_p[k]
            # Regularize to prevent division by zero or negative stiffness
            dU_s = -self.d_est_p / ca.fmax(stiffness_ref, 1.0)
            
            # Offset-free Tracking cost formulation
            cost += self.Q * (self.F_pred[k+1] - self.f_ref_p[k])**2 + self.R * (self.dU[k] - dU_s)**2
            
            # Slew rate constraint (velocity limit)
            self.opti.subject_to(self.dU[k] >= -self.max_du_p)
            self.opti.subject_to(self.dU[k] <= self.max_du_p)
            
            # Absolute position constraint
            U_k = U_k + self.dU[k]
            self.opti.subject_to(U_k >= -self.output_limit)
            self.opti.subject_to(U_k <= self.output_limit)
            
            # Physics constraint: prevent dropping the object or negative forces
            self.opti.subject_to(self.F_pred[k+1] >= self.min_f_p[k])
            
        self.opti.minimize(cost)
        
        p_opts = {"expand": True, "print_time": False}
        s_opts = {"max_iter": 100, "print_level": 0, "tol": 1e-3, "acceptable_tol": 1e-2}
        self.opti.solver("ipopt", p_opts, s_opts)

    def _sync_intent_policy(self):
        cfg = self.intent_policy.config
        cfg.pre_contact_force_threshold = float(self.pre_contact_force_threshold)
        cfg.pre_contact_force_scale = float(self.pre_contact_force_scale)
        cfg.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

        cfg.release_target_threshold = float(self.release_target_threshold)
        cfg.release_contact_threshold = float(self.release_contact_threshold)
        cfg.release_contact_velocity_scale = float(self.release_contact_velocity_scale)
        cfg.release_contact_hysteresis = float(self.release_contact_hysteresis)
        cfg.release_transition_ramp_time = float(self.release_transition_ramp_time)
        cfg.release_hold_nonnegative = bool(self.release_hold_nonnegative)
        cfg.release_full_scale_force = float(self.release_full_scale_force)
        cfg.release_base_open = float(self.release_base_open)
        cfg.release_extra_open = float(self.release_extra_open)
        cfg.release_curve_gain = float(self.release_curve_gain)

        cfg.low_force_target_threshold = float(self.low_force_target_threshold)
        cfg.low_force_velocity_scale = float(self.low_force_velocity_scale)
        cfg.observer_windup_target_threshold = float(self.observer_windup_target_threshold)
        cfg.observer_windup_force_threshold = float(self.observer_windup_force_threshold)

    def _normalize_target_sequence(self, target_force):
        return self.intent_policy.normalize_target_sequence(target_force, self.N)

    def _select_phase(self, current_force, target_f0):
        return self.intent_policy.select_phase(current_force, target_f0)

    def _set_release_observer_state(self, current_force, damp=0.5):
        self.F_est = max(0.0, float(current_force))
        self.d_est *= float(np.clip(damp, 0.0, 1.0))

    def _handle_precontact_phase(self, current_force, target_f0, dt):
        command_du, new_output = self.intent_policy.precontact_command(
            last_output=self.last_output,
            target_f0=target_f0,
            dt=dt,
            output_limit=self.output_limit,
            max_velocity=self.max_velocity,
        )

        self.last_dU = float(command_du)
        self.last_output = float(new_output)
        self._set_release_observer_state(current_force, damp=0.5)

        self.last_error = float(target_f0 - current_force)
        self.last_p = command_du
        self.last_i = float(self.d_est)
        self.last_d = 0.0
        self.last_total = self.last_output
        self.was_releasing = (float(target_f0) < float(self.release_target_threshold))
        return self.last_output

    def _release_open_ratio(self, target_f0):
        return self.intent_policy.release_open_ratio(target_f0)

    def _handle_release_phase(self, current_force, target_f0, dt):
        optimal_du, new_output, _ = self.intent_policy.release_command(
            last_output=self.last_output,
            current_force=current_force,
            target_f0=target_f0,
            dt=dt,
            output_limit=self.output_limit,
            max_velocity=self.max_velocity,
        )

        self.last_dU = float(optimal_du)
        self.last_output = float(new_output)

        self._set_release_observer_state(current_force, damp=0.5)

        self.last_error = float(target_f0 - current_force)
        self.last_p = optimal_du
        self.last_i = float(self.d_est)
        self.last_d = 0.0
        self.last_total = self.last_output
        self.was_releasing = True
        return self.last_output

    def update(self, current_force, dt, z_accel=0.0, target_force=1.5):
        """Solves one MPC step and returns the next command increment.

        Args:
            current_force: Measured current grasp/contact force.
            dt: Loop timestep in seconds.
            z_accel: External vertical acceleration estimate.
            target_force: Scalar target or sequence over the prediction horizon.

        Returns:
            Next actuator command increment after MPC optimization.
        """
        import numpy as np
        if dt <= 0.0: return self.last_output
        self._sync_intent_policy()
        current_force = max(0.0, float(current_force))
        target_force_seq = self._normalize_target_sequence(target_force)
        target_f0 = float(target_force_seq[0])

        phase = self._select_phase(current_force, target_f0)
        if phase == ForceControlPhase.PRECONTACT:
            return self._handle_precontact_phase(current_force, target_f0, dt)
        if phase == ForceControlPhase.RELEASE:
            return self._handle_release_phase(current_force, target_f0, dt)

        # Transition from release->grasp: clear observer bias and stale warm-start.
        if self.was_releasing:
            self.was_releasing = False
            self.F_est = max(0.0, float(current_force))
            self.d_est = 0.0
            self.last_dU = 0.0
                
        # Estimator update (Extended State Observer)
        if self.last_dU is not None:
            stiffness_est = self.k0 + self.k1 * self.F_est
            F_model = self.F_est + stiffness_est * self.last_dU + self.d_est
            
            meas_error = current_force - F_model
            
            # Update state and disturbance
            self.F_est = F_model + self.L_f * meas_error
            self.d_est = self.d_est + self.L_d * meas_error
            
            target_f0 = target_force_seq[0]
            # Prevent disturbance windup if dropping or target is zero
            if self.intent_policy.should_damp_observer(target_f0, current_force):
                self.d_est *= 0.1  
        else:
            self.F_est = current_force
            self.d_est = 0.0
            
        # Determine minimum required force to prevent slip
        safe_mu = max(self.mu, 1e-6)
        calculated_slip = (self.m * (9.81 + z_accel)) / (2.0 * safe_mu)
        f_min_slip = min(calculated_slip, 4.0)
        base_f_req = f_min_slip * self.safety_margin
        
        f_ref_horizon = np.zeros(self.N)
        f_req_horizon = np.zeros(self.N)
        
        dynamic_velocity_limit = self.intent_policy.low_force_velocity_limit(self.max_velocity, target_force_seq[0])
            
        for k in range(self.N):
            if target_force_seq[k] < self.intent_policy.config.low_force_target_threshold:
                f_ref_horizon[k] = target_force_seq[k]
                f_req_horizon[k] = 0.0
            else:
                f_ref_horizon[k] = max(target_force_seq[k], base_f_req)
                f_req_horizon[k] = base_f_req
        
        max_du = dynamic_velocity_limit * dt

        # Set parameters
        self.opti.set_value(self.f_curr_p, float(self.F_est))
        self.opti.set_value(self.d_est_p, float(self.d_est))
        self.opti.set_value(self.f_ref_p, f_ref_horizon)
        self.opti.set_value(self.u_curr_p, float(self.last_output))
        self.opti.set_value(self.max_du_p, float(max_du))
        self.opti.set_value(self.min_f_p, f_req_horizon)
        
        # Warm start
        try:
            prev_dU = self.opti.debug.value(self.dU)
            if isinstance(prev_dU, np.ndarray) and len(prev_dU) > 1:
                shifted_dU = np.append(prev_dU[1:], prev_dU[-1])
            else:
                shifted_dU = np.zeros(self.N)
            self.opti.set_initial(self.dU, shifted_dU)
        except (RuntimeError, TypeError, ValueError):
            self.opti.set_initial(self.dU, np.zeros(self.N))
            
        # Solve NLP
        try:
            sol = self.opti.solve()
            dU_vals = np.array(sol.value(self.dU)).flatten()
            optimal_du = float(dU_vals[0])
        except (RuntimeError, TypeError, ValueError, IndexError):
            # Fallback on failure: use error-proportional slew instead of stale debug values.
            fallback_err = float(f_ref_horizon[0] - max(0.0, current_force))
            optimal_du = float(np.clip(0.05 * fallback_err, -max_du, max_du))
            
        self.last_dU = optimal_du
            
        raw_output = self.last_output + optimal_du
        
        self.last_output = float(np.clip(raw_output, -self.output_limit, self.output_limit))
        
        # Logging vars
        self.last_error = float(f_ref_horizon[0] - current_force)
        self.last_p = optimal_du   
        self.last_i = float(self.d_est)
        self.last_d = float(current_force - self.F_est)
        self.last_total = self.last_output
        
        return self.last_output

"""Robust nonlinear MPC feedback controller for force control."""

import numpy as np
import casadi as ca

from robot_grasp.control.policies.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)


class RobustGraspMPC:
    """Robust nonlinear MPC force controller with observer and intent phases."""

    def __init__(
        self,
        block_mass=0.01,
        friction_coeff=1.0,
        dt=0.02,
        horizon=4,
        safety_margin=1.5,
        output_limit=0.5,
        max_velocity=2.0,
    ):
        """Initialize MPC model, policy parameters, and optimization problem."""

        self.m = block_mass
        self.mu = friction_coeff
        self.dt = dt
        self.N = horizon
        self.safety_margin = safety_margin

        self.output_limit = output_limit
        self.max_velocity = max_velocity

        self.k0 = 800.0
        self.k1 = 100.0

        self.Q = 1.0
        self.R = 1.0

        self.L_f = 0.3
        self.L_d = 0.1

        self.F_est = 0.0
        self.d_est = 0.0

        self.last_output = 0.0
        self.last_error = 0.0
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_total = 0.0
        self.last_dU = None
        self.was_releasing = False

        self.pre_contact_force_threshold = 0.05
        self.pre_contact_force_scale = 2
        self.pre_contact_velocity_scale = 1.0

        self.release_target_threshold = -1e-6
        self.release_contact_threshold = 0.10
        self.release_contact_velocity_scale = 0.35
        self.release_hold_nonnegative = True
        self.release_full_scale_force = 0.5
        self.release_base_open = 0.20
        self.release_extra_open = 0.50
        self.release_curve_gain = 2.5

        self.low_force_target_threshold = 0.10
        self.low_force_velocity_scale = 0.25
        self.observer_windup_target_threshold = 0.10
        self.observer_windup_force_threshold = 0.10
        self.observer_error_alpha = 0.20
        self.observer_disturbance_leak = 0.02
        self.observer_disturbance_limit = 3.0
        self._observer_error_filtered = 0.0

        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())

        # Contact transition shaping to avoid abrupt torque/command jumps when
        # crossing from pre-contact into force-tracking.
        self.contact_phase_enter_force = 0.08
        self.contact_phase_exit_force = 0.03
        self.contact_transition_settle_force = 0.25
        self.contact_transition_min_blend = 0.20
        self.contact_transition_blend_exponent = 2.0
        self._last_phase = ForceControlPhase.PRECONTACT

        # Target sign-flip guard (e.g. fast negative -> positive transitions).
        # Forces a short neutral crossing and temporarily reduces MPC slew.
        self.sign_flip_target_deadband = 0.05
        self.sign_flip_guard_duration = 0.14
        self.sign_flip_neutral_velocity_scale = 0.18
        self.sign_flip_track_velocity_scale = 0.35
        self._sign_flip_guard_remaining = 0.0
        self._last_nonzero_target_sign = 0

        self.opti = ca.Opti()

        self.dU = self.opti.variable(self.N)
        self.F_pred = self.opti.variable(self.N + 1)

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
            stiffness = self.k0 + self.k1 * self.F_pred[k]
            f_next = self.F_pred[k] + stiffness * self.dU[k] + self.d_est_p

            self.opti.subject_to(self.F_pred[k + 1] == f_next)

            stiffness_ref = self.k0 + self.k1 * self.f_ref_p[k]
            dU_s = -self.d_est_p / ca.fmax(stiffness_ref, 1.0)

            cost += self.Q * (self.F_pred[k + 1] - self.f_ref_p[k]) ** 2 + self.R * (self.dU[k] - dU_s) ** 2

            self.opti.subject_to(self.dU[k] >= -self.max_du_p)
            self.opti.subject_to(self.dU[k] <= self.max_du_p)

            U_k = U_k + self.dU[k]
            self.opti.subject_to(U_k >= -self.output_limit)
            self.opti.subject_to(U_k <= self.output_limit)

            self.opti.subject_to(self.F_pred[k + 1] >= self.min_f_p[k])

        self.opti.minimize(cost)

        p_opts = {"expand": True, "print_time": False}
        s_opts = {"max_iter": 100, "print_level": 0, "tol": 1e-3, "acceptable_tol": 1e-2}
        self.opti.solver("ipopt", p_opts, s_opts)

    def _sync_intent_policy(self):
        """Copy live controller tuning fields into the shared intent policy."""

        cfg = self.intent_policy.config
        cfg.pre_contact_force_threshold = float(self.pre_contact_force_threshold)
        cfg.pre_contact_force_scale = float(self.pre_contact_force_scale)
        cfg.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

        cfg.release_target_threshold = float(self.release_target_threshold)
        cfg.release_contact_threshold = float(self.release_contact_threshold)
        cfg.release_contact_velocity_scale = float(self.release_contact_velocity_scale)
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
        """Normalize target force input to fixed prediction horizon length."""

        return self.intent_policy.normalize_target_sequence(target_force, self.N)

    def _select_phase(self, current_force, target_f0):
        """Select current force-control phase."""

        return self.intent_policy.select_phase(current_force, target_f0)

    def _select_phase_with_hysteresis(self, current_force, target_f0):
        """Select phase with hysteresis around first-contact transition.

        Release intent always takes priority. For pre-contact <-> track, we use
        force hysteresis to reduce phase chattering when contact force hovers
        near the threshold.
        """

        base_phase = self._select_phase(current_force, target_f0)
        if base_phase == ForceControlPhase.RELEASE:
            self._last_phase = ForceControlPhase.RELEASE
            return ForceControlPhase.RELEASE

        if self._last_phase == ForceControlPhase.RELEASE:
            self._last_phase = ForceControlPhase.PRECONTACT

        enter_f = float(max(0.0, self.contact_phase_enter_force))
        exit_f = float(max(0.0, self.contact_phase_exit_force))
        if exit_f >= enter_f:
            exit_f = max(0.0, enter_f * 0.5)

        if self._last_phase == ForceControlPhase.PRECONTACT:
            phase = ForceControlPhase.TRACK if float(current_force) >= enter_f else ForceControlPhase.PRECONTACT
        else:
            phase = ForceControlPhase.PRECONTACT if float(current_force) <= exit_f else ForceControlPhase.TRACK

        self._last_phase = phase
        return phase

    def _contact_transition_blend(self, current_force):
        """Return [min_blend, 1] blend factor for early contact soft-start."""

        current_f = float(max(0.0, current_force))
        pre_contact_thr = float(max(0.0, self.intent_policy.config.pre_contact_force_threshold))
        settle_force = float(max(pre_contact_thr + 1e-6, self.contact_transition_settle_force))
        min_blend = float(np.clip(self.contact_transition_min_blend, 0.01, 1.0))
        blend_exp = float(np.clip(self.contact_transition_blend_exponent, 0.5, 4.0))

        if current_f <= pre_contact_thr:
            return min_blend
        if current_f >= settle_force:
            return 1.0

        alpha = (current_f - pre_contact_thr) / (settle_force - pre_contact_thr)
        alpha = float(np.clip(alpha, 0.0, 1.0))
        shaped = float(alpha ** blend_exp)
        return float(min_blend + ((1.0 - min_blend) * shaped))

    def _target_sign(self, target_value):
        """Return -1/0/+1 with deadband around zero to avoid chatter."""

        deadband = float(max(0.0, self.sign_flip_target_deadband))
        val = float(target_value)
        if val > deadband:
            return 1
        if val < -deadband:
            return -1
        return 0

    def _update_sign_flip_guard(self, target_f0, dt):
        """Track target polarity changes and maintain sign-flip guard timer."""

        dt = max(0.0, float(dt))
        current_sign = int(self._target_sign(target_f0))
        prev_sign = int(self._last_nonzero_target_sign)

        if prev_sign != 0 and current_sign != 0 and current_sign != prev_sign:
            self._sign_flip_guard_remaining = max(
                float(self._sign_flip_guard_remaining),
                float(max(0.0, self.sign_flip_guard_duration)),
            )

        if current_sign != 0:
            self._last_nonzero_target_sign = current_sign

        active = float(self._sign_flip_guard_remaining) > 1e-9
        if active and dt > 0.0:
            self._sign_flip_guard_remaining = max(0.0, float(self._sign_flip_guard_remaining) - dt)

        return bool(active), int(current_sign if current_sign != 0 else self._last_nonzero_target_sign)

    def _neutral_crossing_step(self, target_sign, dt, target_f0, current_force):
        """During sign-flip guard, softly drive output toward 0 before reversing."""

        target_sign = int(target_sign)
        if target_sign == 0 or dt <= 0.0:
            return None

        current_output = float(self.last_output)
        needs_neutral_cross = ((target_sign > 0) and (current_output < -1e-9)) or (
            (target_sign < 0) and (current_output > 1e-9)
        )
        if not needs_neutral_cross:
            return None

        vel_scale = float(np.clip(float(self.sign_flip_neutral_velocity_scale), 0.01, 1.0))
        max_du = float(max(1e-6, float(self.max_velocity) * vel_scale * float(dt)))
        desired_du = -current_output
        command_du = float(np.clip(desired_du, -max_du, max_du))
        new_output = float(np.clip(current_output + command_du, -self.output_limit, self.output_limit))

        self.last_dU = float(command_du)
        self.last_output = float(new_output)
        self.last_error = float(target_f0 - current_force)
        self.last_p = float(command_du)
        self.last_i = float(self.d_est)
        self.last_d = 0.0
        self.last_total = float(new_output)

        self._set_release_observer_state(current_force, damp=0.35)
        return float(new_output)

    def _set_release_observer_state(self, current_force, damp=0.5):
        """Reset/damp observer states when entering release/open-loop transitions."""

        self.F_est = max(0.0, float(current_force))
        self.d_est *= float(np.clip(damp, 0.0, 1.0))
        self._observer_error_filtered *= float(np.clip(damp, 0.0, 1.0))

    def _handle_precontact_phase(self, current_force, target_f0, dt):
        """Compute pre-contact command update and maintain observer compatibility."""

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
        self.was_releasing = float(target_f0) < float(self.release_target_threshold)
        return self.last_output

    def _release_open_ratio(self, target_f0):
        """Return normalized open ratio for negative release target magnitude."""

        return self.intent_policy.release_open_ratio(target_f0)

    def _handle_release_phase(self, current_force, target_f0, dt):
        """Compute release/open command update with contact-aware gating."""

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
        """Solve one MPC step and return bounded control output."""

        if dt <= 0.0:
            return self.last_output
        self._sync_intent_policy()
        current_force = max(0.0, float(current_force))
        target_force_seq = self._normalize_target_sequence(target_force)
        target_f0 = float(target_force_seq[0])

        sign_flip_guard_active, effective_target_sign = self._update_sign_flip_guard(target_f0, dt)
        if sign_flip_guard_active:
            guarded_output = self._neutral_crossing_step(
                effective_target_sign,
                dt,
                target_f0,
                current_force,
            )
            if guarded_output is not None:
                return float(guarded_output)

        phase = self._select_phase_with_hysteresis(current_force, target_f0)
        if phase == ForceControlPhase.PRECONTACT:
            return self._handle_precontact_phase(current_force, target_f0, dt)
        if phase == ForceControlPhase.RELEASE:
            return self._handle_release_phase(current_force, target_f0, dt)

        contact_blend = self._contact_transition_blend(current_force)

        if self.was_releasing:
            self.was_releasing = False
            self.F_est = max(0.0, float(current_force))
            self.d_est = 0.0
            self.last_dU = 0.0
            self._observer_error_filtered = 0.0

        if self.last_dU is not None:
            stiffness_est = self.k0 + self.k1 * self.F_est
            F_model = self.F_est + stiffness_est * self.last_dU + self.d_est

            meas_error = current_force - F_model

            observer_alpha = float(np.clip(float(getattr(self, "observer_error_alpha", 0.20)), 0.01, 1.0))
            disturbance_leak = float(np.clip(float(getattr(self, "observer_disturbance_leak", 0.02)), 0.0, 0.20))
            disturbance_limit = max(0.05, float(getattr(self, "observer_disturbance_limit", 3.0)))
            ld_eff = float(np.clip(float(getattr(self, "L_d", 0.1)), 0.0, 0.2))

            self._observer_error_filtered = (
                (1.0 - observer_alpha) * self._observer_error_filtered
                + observer_alpha * meas_error
            )

            lf_eff = float(self.L_f) * float(contact_blend)
            ld_eff = float(ld_eff) * float(contact_blend)
            self.F_est = F_model + lf_eff * self._observer_error_filtered
            d_est_next = ((1.0 - disturbance_leak) * self.d_est) + (ld_eff * self._observer_error_filtered)
            self.d_est = float(np.clip(d_est_next, -disturbance_limit, disturbance_limit))

            target_f0 = target_force_seq[0]
            if self.intent_policy.should_damp_observer(target_f0, current_force):
                self.d_est *= 0.1
                self._observer_error_filtered *= 0.5
        else:
            self.F_est = current_force
            self.d_est = 0.0
            self._observer_error_filtered = 0.0

        safe_mu = max(self.mu, 1e-6)
        calculated_slip = (self.m * (9.81 + z_accel)) / (2.0 * safe_mu)
        f_min_slip = min(calculated_slip, 4.0)
        base_f_req = f_min_slip * self.safety_margin

        f_ref_horizon = np.zeros(self.N)
        f_req_horizon = np.zeros(self.N)

        dynamic_velocity_limit = self.intent_policy.low_force_velocity_limit(self.max_velocity, target_force_seq[0])
        dynamic_velocity_limit = float(dynamic_velocity_limit) * float(contact_blend)
        if sign_flip_guard_active:
            dynamic_velocity_limit = float(dynamic_velocity_limit) * float(
                np.clip(float(self.sign_flip_track_velocity_scale), 0.05, 1.0)
            )

        for k in range(self.N):
            if target_force_seq[k] < self.intent_policy.config.low_force_target_threshold:
                f_ref_horizon[k] = target_force_seq[k]
                f_req_horizon[k] = 0.0
            else:
                f_ref_horizon[k] = max(target_force_seq[k], base_f_req)
                f_req_horizon[k] = base_f_req

        max_du = dynamic_velocity_limit * dt

        self.opti.set_value(self.f_curr_p, float(self.F_est))
        self.opti.set_value(self.d_est_p, float(self.d_est))
        self.opti.set_value(self.f_ref_p, f_ref_horizon)
        self.opti.set_value(self.u_curr_p, float(self.last_output))
        self.opti.set_value(self.max_du_p, float(max_du))
        self.opti.set_value(self.min_f_p, f_req_horizon)

        try:
            prev_dU = self.opti.debug.value(self.dU)
            if isinstance(prev_dU, np.ndarray) and len(prev_dU) > 1:
                shifted_dU = np.append(prev_dU[1:], prev_dU[-1])
            else:
                shifted_dU = np.zeros(self.N)
            self.opti.set_initial(self.dU, shifted_dU)
        except (RuntimeError, TypeError, ValueError):
            self.opti.set_initial(self.dU, np.zeros(self.N))

        try:
            sol = self.opti.solve()
            dU_vals = np.array(sol.value(self.dU)).flatten()
            optimal_du = float(dU_vals[0])
        except (RuntimeError, TypeError, ValueError, IndexError):
            fallback_err = float(f_ref_horizon[0] - max(0.0, current_force))
            optimal_du = float(np.clip(0.05 * fallback_err, -max_du, max_du))

        self.last_dU = optimal_du

        raw_output = self.last_output + optimal_du

        self.last_output = float(np.clip(raw_output, -self.output_limit, self.output_limit))

        self.last_error = float(f_ref_horizon[0] - current_force)
        self.last_p = optimal_du
        self.last_i = float(self.d_est)
        self.last_d = float(current_force - self.F_est)
        self.last_total = self.last_output

        return self.last_output

"""Robust nonlinear MPC feedback controller for force control."""

from __future__ import annotations

import logging
from enum import Enum
from typing import Union

import numpy as np
import casadi as ca

from robot_grasp.robotics.control.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)

logger = logging.getLogger(__name__)


class ContactMode(str, Enum):
    """Contact mode classification for adaptive MPC behavior."""

    RIGID = "rigid"  # Fast force rise, high stiffness
    SOFT_ELASTIC = "soft_elastic"  # Slow force rise, low stiffness, elastic recovery
    SOFT_PLASTIC = "soft_plastic"  # Slow force rise, hysteresis, permanent deformation
    SLIPPING = "slipping"  # Tangential motion, reduced effective normal stiffness
    NO_CONTACT = "no_contact"  # Below contact threshold


class RobustGraspMPC:
    """Robust nonlinear MPC force controller with observer and intent phases."""

    def __init__(
        self,
        block_mass: float = 0.01,
        friction_coeff: float = 1.0,
        dt: float = 0.02,
        horizon: int = 4,
        safety_margin: float = 1.5,
        output_limit: float = 0.5,
        max_velocity: float = 2.0,
        soft_contact_enable: bool = True,
    ) -> None:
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

        # Soft contact detection and adaptation
        self.soft_contact_enable = bool(soft_contact_enable)
        self.contact_mode = ContactMode.NO_CONTACT
        self._last_contact_mode = ContactMode.NO_CONTACT
        self._force_rise_rate_history = []  # Recent force rise rates for mode detection
        self._contact_mode_hysteresis_count = 0

        # Soft contact parameters (adaptive based on mode)
        # These are defaults; will be updated by _update_observer_gains_for_mode()
        self.soft_contact_stiffness_n_per_m = 1000.0  # Typical soft gel: 0.8-1.2 kN/m
        self.soft_contact_time_constant_s = 0.100  # 100 ms typical rise time
        self.soft_contact_nonlinearity_factor = 0.3  # Depth^2 effect
        self.soft_contact_force_rise_threshold = 0.05  # N/s - threshold between rigid/soft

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

    def _detect_contact_mode(self, current_force: float, F_est: float, last_dU: float, dt: float) -> ContactMode:
        """Detect contact mode (rigid vs soft) based on force rise rate and observer state.
        
        Returns ContactMode enum classifying the contact type.
        """
        if not self.soft_contact_enable:
            return ContactMode.RIGID

        pre_contact_thr = float(max(0.0, self.intent_policy.config.pre_contact_force_threshold))
        if float(current_force) < pre_contact_thr:
            return ContactMode.NO_CONTACT

        # Estimate force rise rate: dF/dt
        if dt > 0.0 and self.last_dU is not None:
            # Use estimated stiffness to infer force rise rate from command
            stiffness = self.k0 + self.k1 * max(F_est, current_force)
            estimated_dF_dt = stiffness * abs(float(last_dU)) / float(dt) if dt > 0 else 0.0
        else:
            estimated_dF_dt = 0.0

        # Track recent force rise rates
        self._force_rise_rate_history.append(estimated_dF_dt)
        if len(self._force_rise_rate_history) > 10:
            self._force_rise_rate_history.pop(0)

        # Compute median force rise rate (robust to outliers)
        if len(self._force_rise_rate_history) >= 3:
            median_rise_rate = float(np.median(self._force_rise_rate_history))
        else:
            median_rise_rate = estimated_dF_dt

        # Threshold-based mode detection: slow rise → soft
        # Rigid: > 0.05 N/s, Soft: < 0.02 N/s
        threshold_fast = float(self.soft_contact_force_rise_threshold)  # 0.05 N/s default
        threshold_slow = threshold_fast * 0.4  # 0.02 N/s

        base_mode = ContactMode.RIGID if median_rise_rate > threshold_fast else ContactMode.SOFT_ELASTIC

        # Apply hysteresis: require N consecutive frames in new mode before switching
        if base_mode != self._last_contact_mode:
            self._contact_mode_hysteresis_count += 1
            hysteresis_threshold = 3  # Need 3 consecutive frames to switch
            if self._contact_mode_hysteresis_count < hysteresis_threshold:
                return self._last_contact_mode
            # Switched modes
            self._last_contact_mode = base_mode
            self._contact_mode_hysteresis_count = 0
        else:
            self._contact_mode_hysteresis_count = 0

        return base_mode

    def _update_observer_gains_for_mode(self, contact_mode: ContactMode) -> None:
        """Adapt observer gains and MPC parameters based on detected contact mode.
        
        Soft contacts require slower observer convergence to avoid overshooting.
        """
        if contact_mode == ContactMode.RIGID:
            # Fast observer for rigid contacts
            self.L_f = 0.30  # Force correction gain
            self.L_d = 0.10  # Disturbance gain
            self.pre_contact_velocity_scale = 1.0
            self.contact_transition_blend_exponent = 2.0
        elif contact_mode == ContactMode.SOFT_ELASTIC:
            # Slower observer for soft, compliant contacts (100-150 ms rise time)
            self.L_f = 0.10  # Reduced correction (longer time constant)
            self.L_d = 0.04  # Reduced disturbance update
            self.pre_contact_velocity_scale = 0.50  # More careful approach
            self.contact_transition_blend_exponent = 1.5  # Smoother transition
        elif contact_mode == ContactMode.SOFT_PLASTIC or contact_mode == ContactMode.SLIPPING:
            # Very conservative for plastic/slipping (high damping, hysteresis)
            self.L_f = 0.08
            self.L_d = 0.02
            self.pre_contact_velocity_scale = 0.35
            self.contact_transition_blend_exponent = 1.0
        else:  # NO_CONTACT
            # Pre-contact: minimal correction
            self.L_f = 0.05
            self.L_d = 0.0
            self.pre_contact_velocity_scale = 1.0
            self.contact_transition_blend_exponent = 1.0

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

    def update(self, current_force: float, dt: float, z_accel: float = 0.0, target_force: Union[float, list, np.ndarray] = 1.5) -> float:
        """Solve one MPC step and return bounded control output."""

        if dt <= 0.0:
            return self.last_output
        self._sync_intent_policy()
        current_force = max(0.0, float(current_force))
        target_force_seq = self._normalize_target_sequence(target_force)
        target_f0 = float(target_force_seq[0])

        # Detect and adapt to contact mode (soft vs rigid)
        if self.last_dU is not None:
            self.contact_mode = self._detect_contact_mode(current_force, self.F_est, self.last_dU, dt)
            self._update_observer_gains_for_mode(self.contact_mode)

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
            logger.debug("MPC solve failed, using proportional fallback (err=%.4f)", fallback_err)

        self.last_dU = optimal_du

        raw_output = self.last_output + optimal_du

        self.last_output = float(np.clip(raw_output, -self.output_limit, self.output_limit))

        self.last_error = float(f_ref_horizon[0] - current_force)
        self.last_p = optimal_du
        self.last_i = float(self.d_est)
        self.last_d = float(current_force - self.F_est)
        self.last_total = self.last_output

        return self.last_output
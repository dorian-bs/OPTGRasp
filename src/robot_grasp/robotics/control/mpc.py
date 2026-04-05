"""Runtime module for robot_grasp.robotics.control.mpc.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.robotics.control.force_intent.ForceControlPhase`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicy`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicyConfig`
    - `robot_grasp.robotics.control.defaults`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""


from __future__ import annotations

import logging
from enum import Enum
from typing import Union

import casadi as ca
import numpy as np

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.control.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
    ReleaseContactState,
)
from . import defaults as control_defaults

logger = logging.getLogger(__name__)


class ContactMode(str, Enum):
    """Contact mode classification used for optional soft-contact adaptation."""

    RIGID = "rigid"
    SOFT_ELASTIC = "soft_elastic"
    NO_CONTACT = "no_contact"


class RobustGraspMPC:
    """Phase-aware MPC force controller with a compact disturbance observer."""

    def __init__(
        self,
        block_mass: float = control_defaults.DEFAULT_MPC_BLOCK_MASS,
        friction_coeff: float = control_defaults.DEFAULT_MPC_FRICTION_COEFF,
        dt: float = control_defaults.DEFAULT_MPC_DT,
        horizon: int = control_defaults.DEFAULT_MPC_HORIZON,
        safety_margin: float = control_defaults.DEFAULT_MPC_SAFETY_MARGIN,
        output_limit: float = control_defaults.DEFAULT_CONTROLLER_OUTPUT_LIMIT,
        max_velocity: float = control_defaults.DEFAULT_MAX_VEL,
        soft_contact_enable: bool = True,
    ) -> None:
        self.m = block_mass
        self.mu = friction_coeff
        self.dt = dt
        self.nominal_dt = float(max(1e-4, dt))
        self.N = horizon
        self.safety_margin = safety_margin

        self.output_limit = output_limit
        self.max_velocity = max_velocity

        self.k0 = control_defaults.DEFAULT_MPC_K0
        self.k1 = control_defaults.DEFAULT_MPC_K1

        self.Q = control_defaults.DEFAULT_MPC_Q
        self.R = control_defaults.DEFAULT_MPC_R

        self.L_f = control_defaults.DEFAULT_MPC_LF
        self.L_d = control_defaults.DEFAULT_MPC_LD
        self.nominal_observer_lf = float(self.L_f)
        self.nominal_observer_ld = float(self.L_d)
        self.observer_disturbance_limit = control_defaults.DEFAULT_MPC_OBSERVER_DISTURBANCE_LIMIT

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

        self.pre_contact_force_threshold = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD
        self.pre_contact_force_scale = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_SCALE
        self.pre_contact_velocity_scale = control_defaults.FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE
        self.nominal_pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)
        self.zero_target_touch_threshold = control_defaults.FORCE_INTENT_ZERO_TARGET_TOUCH_THRESHOLD
        self.zero_target_release_open_ratio = control_defaults.FORCE_INTENT_ZERO_TARGET_RELEASE_OPEN_RATIO

        self.release_target_threshold = control_defaults.FORCE_INTENT_RELEASE_TARGET_THRESHOLD
        self.release_contact_threshold = control_defaults.FORCE_INTENT_RELEASE_CONTACT_THRESHOLD
        self.release_contact_hysteresis = control_defaults.FORCE_INTENT_RELEASE_CONTACT_HYSTERESIS
        self.release_contact_confirm_steps = control_defaults.FORCE_INTENT_RELEASE_CONTACT_CONFIRM_STEPS
        self.release_noise_force_floor = control_defaults.FORCE_INTENT_RELEASE_NOISE_FORCE_FLOOR
        self.release_contact_filter_alpha = control_defaults.FORCE_INTENT_RELEASE_CONTACT_FILTER_ALPHA
        self.release_contact_velocity_scale = control_defaults.FORCE_INTENT_RELEASE_CONTACT_VELOCITY_SCALE
        self.release_hold_nonnegative = control_defaults.FORCE_INTENT_RELEASE_HOLD_NONNEGATIVE
        self.release_full_scale_force = control_defaults.FORCE_INTENT_RELEASE_FULL_SCALE_FORCE
        self.release_base_open = control_defaults.FORCE_INTENT_RELEASE_BASE_OPEN
        self.release_extra_open = control_defaults.FORCE_INTENT_RELEASE_EXTRA_OPEN
        self.release_curve_gain = control_defaults.FORCE_INTENT_RELEASE_CURVE_GAIN

        self._release_contact_state = ReleaseContactState()
        self._release_force_filtered = 0.0
        self._release_in_contact = False
        self._release_contact_steps = 0
        self._release_nocontact_steps = 0

        self.low_force_target_threshold = control_defaults.FORCE_INTENT_LOW_FORCE_TARGET_THRESHOLD
        self.low_force_precontact_output_ratio = control_defaults.FORCE_INTENT_LOW_FORCE_PRECONTACT_OUTPUT_RATIO
        self.low_force_velocity_scale = control_defaults.FORCE_INTENT_LOW_FORCE_VELOCITY_SCALE
        self.observer_windup_target_threshold = control_defaults.FORCE_INTENT_OBSERVER_WINDUP_TARGET_THRESHOLD
        self.observer_windup_force_threshold = control_defaults.FORCE_INTENT_OBSERVER_WINDUP_FORCE_THRESHOLD
        self.open_loop_force_tolerance = control_defaults.FORCE_INTENT_OPEN_LOOP_FORCE_TOLERANCE

        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())
        self._sync_release_contact_cache()

        self.soft_contact_enable = bool(soft_contact_enable)
        self.soft_contact_force_rise_threshold = control_defaults.DEFAULT_MPC_SOFT_CONTACT_FORCE_RISE_THRESHOLD
        self.soft_contact_force_rise_hysteresis = 0.25 * self.soft_contact_force_rise_threshold
        self.soft_contact_confirm_steps = 3
        self.rigid_contact_confirm_steps = 2
        self.contact_mode = ContactMode.NO_CONTACT
        self._last_contact_force = None
        self._soft_contact_candidate_steps = 0
        self._rigid_contact_candidate_steps = 0

        self._solver_signature: tuple[int, float] | None = None
        self._rebuild_solver()

    def _rebuild_solver(self) -> None:
        """Build (or rebuild) the CasADi Opti QP graph and configure the solver.

        Stores a ``_solver_signature`` so callers can skip redundant rebuilds.
        Uses reference-based stiffness linearization so the problem is a proper QP.
        """

        self.opti = ca.Opti()

        self.dU = self.opti.variable(self.N)
        self.F_pred = self.opti.variable(self.N + 1)

        self.f_curr_p = self.opti.parameter()
        self.d_est_p = self.opti.parameter()
        self.f_ref_p = self.opti.parameter(self.N)
        self.u_curr_p = self.opti.parameter()
        self.max_du_p = self.opti.parameter()
        self.dt_p = self.opti.parameter()
        self.min_f_p = self.opti.parameter(self.N)
        self.q_p = self.opti.parameter()
        self.r_p = self.opti.parameter()
        self.force_err_scale_p = self.opti.parameter()
        self.du_err_scale_p = self.opti.parameter()

        cost = 0.0
        self.opti.subject_to(self.F_pred[0] == self.f_curr_p)

        u_k = self.u_curr_p
        for k in range(self.N):
            # Reference-based stiffness keeps the dynamics linear in dU → proper QP.
            stiffness = self.k0 + self.k1 * self.f_ref_p[k]
            f_next = self.F_pred[k] + self.dt_p * (stiffness * self.dU[k] + (self.d_est_p / self.nominal_dt))

            self.opti.subject_to(self.F_pred[k + 1] == f_next)

            stiffness_ref = self.k0 + self.k1 * self.f_ref_p[k]
            d_u_s = -(self.d_est_p / self.nominal_dt) / ca.fmax(stiffness_ref, 1.0)

            # Keep tracking and slew terms dimensionless so Q/R tuning stays meaningful.
            force_err_norm = (self.F_pred[k + 1] - self.f_ref_p[k]) / self.force_err_scale_p
            du_err_norm = (self.dU[k] - d_u_s) / self.du_err_scale_p
            cost += self.q_p * (force_err_norm ** 2) + self.r_p * (du_err_norm ** 2)

            self.opti.subject_to(self.dU[k] >= -self.max_du_p)
            self.opti.subject_to(self.dU[k] <= self.max_du_p)

            u_k = u_k + (self.dU[k] * self.dt_p)
            self.opti.subject_to(u_k >= -self.output_limit)
            self.opti.subject_to(u_k <= self.output_limit)

            self.opti.subject_to(self.F_pred[k + 1] >= self.min_f_p[k])

        self.opti.minimize(cost)

        p_opts = {"print_time": False}
        try:
            s_opts_sqp: dict = {
                "qpsol": "qpoases",
                "print_header": False,
                "print_iteration": False,
                "print_status": False,
                "print_time": False,
                "max_iter": 20,
                "qpsol_options": {"printLevel": "none", "nWSR": 250},
            }
            self.opti.solver("sqpmethod", s_opts_sqp)
        except Exception:
            log_event(
                logger,
                logging.WARNING,
                "mpc.solver_fallback",
                "sqpmethod+qpOASES unavailable, falling back to IPOPT",
            )
            s_opts_ipopt: dict = {"max_iter": 100, "print_level": 0, "tol": 1e-3, "acceptable_tol": 1e-2}
            self.opti.solver("ipopt", p_opts, s_opts_ipopt)

        self._solver_signature = (self.N, self.output_limit)

    def update_solver_config(self, horizon: int | None = None, output_limit: float | None = None) -> None:
        """Rebuild the Opti graph only when horizon or output_limit actually changed."""

        if horizon is not None:
            self.N = int(horizon)
        if output_limit is not None:
            self.output_limit = float(output_limit)
        new_sig = (self.N, self.output_limit)
        if new_sig != self._solver_signature:
            self._rebuild_solver()

    def _sync_release_contact_cache(self) -> None:
        """Mirror canonical release-contact state into legacy attributes."""

        state = self._release_contact_state
        self._release_force_filtered = float(state.filtered_force)
        self._release_in_contact = bool(state.in_contact)
        self._release_contact_steps = int(state.contact_steps)
        self._release_nocontact_steps = int(state.nocontact_steps)

    def _sync_intent_policy(self):
        """Copy runtime fields into the shared intent policy."""

        self.intent_policy.sync_from_source(self)

    def _reset_contact_mode_debounce(self) -> None:
        """Reset soft/rigid contact-mode debounce counters."""

        self._soft_contact_candidate_steps = 0
        self._rigid_contact_candidate_steps = 0

    def _detect_contact_mode(self, current_force: float, dt: float) -> ContactMode:
        """Detect contact mode from force rise-rate with explicit hysteresis/debounce."""

        pre_contact_thr = float(max(0.0, self.intent_policy.config.pre_contact_force_threshold))
        current = max(0.0, float(current_force))
        if current < pre_contact_thr:
            self._last_contact_force = current
            self._reset_contact_mode_debounce()
            return ContactMode.NO_CONTACT

        if not self.soft_contact_enable:
            self._last_contact_force = current
            self._reset_contact_mode_debounce()
            return ContactMode.RIGID

        if self._last_contact_force is None or dt <= 0.0:
            self._last_contact_force = current
            self._reset_contact_mode_debounce()
            return ContactMode.RIGID

        rise_rate = abs(current - float(self._last_contact_force)) / float(dt)
        self._last_contact_force = current

        threshold = float(max(1e-6, self.soft_contact_force_rise_threshold))
        hysteresis = float(max(0.0, self.soft_contact_force_rise_hysteresis))
        enter_soft_thr = float(max(1e-6, threshold - hysteresis))
        exit_soft_thr = float(threshold + hysteresis)
        soft_confirm_steps = max(1, int(self.soft_contact_confirm_steps))
        rigid_confirm_steps = max(1, int(self.rigid_contact_confirm_steps))

        mode = self.contact_mode if self.contact_mode != ContactMode.NO_CONTACT else ContactMode.RIGID
        if mode == ContactMode.SOFT_ELASTIC:
            if rise_rate >= exit_soft_thr:
                self._rigid_contact_candidate_steps += 1
            else:
                self._rigid_contact_candidate_steps = 0
            self._soft_contact_candidate_steps = 0
            if self._rigid_contact_candidate_steps >= rigid_confirm_steps:
                self._rigid_contact_candidate_steps = 0
                return ContactMode.RIGID
            return ContactMode.SOFT_ELASTIC

        if rise_rate <= enter_soft_thr:
            self._soft_contact_candidate_steps += 1
        else:
            self._soft_contact_candidate_steps = 0
        self._rigid_contact_candidate_steps = 0

        if self._soft_contact_candidate_steps >= soft_confirm_steps:
            self._soft_contact_candidate_steps = 0
            return ContactMode.SOFT_ELASTIC
        return ContactMode.RIGID

    def _update_observer_gains_for_mode(self, contact_mode: ContactMode) -> None:
        """Use nominal gains for rigid contact and conservative gains for soft contact."""

        if not self.soft_contact_enable:
            return

        if contact_mode == ContactMode.SOFT_ELASTIC:
            self.L_f = control_defaults.DEFAULT_MPC_SOFT_CONTACT_LF
            self.L_d = control_defaults.DEFAULT_MPC_SOFT_CONTACT_LD
            self.pre_contact_velocity_scale = control_defaults.DEFAULT_MPC_SOFT_CONTACT_PRECONTACT_VEL_SCALE
            self.intent_policy.config.pre_contact_velocity_scale = control_defaults.DEFAULT_MPC_SOFT_CONTACT_PRECONTACT_VEL_SCALE
            return

        self.L_f = float(self.nominal_observer_lf)
        self.L_d = float(self.nominal_observer_ld)
        self.pre_contact_velocity_scale = float(
            getattr(
                self,
                "nominal_pre_contact_velocity_scale",
                control_defaults.FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE,
            )
        )
        self.intent_policy.config.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

    def _set_release_observer_state(self, current_force):
        """Reset observer state when leaving closed-loop tracking."""

        self.F_est = max(0.0, float(current_force))
        self.d_est = 0.0

    def _normalized_dt(self, dt: float) -> float:
        """Clamp runtime dt to a stable range around the nominal controller dt."""

        nominal_dt = float(max(1e-4, self.dt))
        return float(np.clip(float(dt), 0.25 * nominal_dt, 4.0 * nominal_dt))

    def _dt_scaled_observer_gain(self, nominal_gain: float, dt: float) -> float:
        """Map nominal per-step gain to the current dt while preserving observer bandwidth."""

        dt_nom = float(max(1e-4, self.dt))
        dt_eff = float(max(1e-6, dt))
        g_nom = float(np.clip(float(nominal_gain), 0.0, 0.999999))
        # Preserve continuous-time equivalent pole when dt changes.
        return float(1.0 - ((1.0 - g_nom) ** (dt_eff / dt_nom)))

    def _apply_open_loop_phase(self, current_force, target_f0, command_du, new_output, was_releasing):
        self.last_dU = float(command_du)
        self._set_release_observer_state(current_force)
        open_loop_output = self.intent_policy.apply_open_loop_bookkeeping(
            controller=self,
            target_f0=target_f0,
            current_force=current_force,
            command_du=command_du,
            new_output=new_output,
        )
        self.last_i = float(self.d_est)
        self.last_total = float(open_loop_output)
        self.was_releasing = bool(was_releasing)
        return float(open_loop_output)

    def _handle_precontact_phase(self, current_force, target_f0, dt):
        command_du, new_output = self.intent_policy.precontact_command(
            last_output=self.last_output,
            target_f0=target_f0,
            dt=dt,
            output_limit=self.output_limit,
            max_velocity=self.max_velocity,
        )
        return self._apply_open_loop_phase(current_force, target_f0, command_du, new_output, was_releasing=False)

    def _update_release_contact_state(self, current_force: float) -> tuple[float, bool]:
        """Filter and debounce release contact state to suppress fingertip-noise spikes."""

        self._release_contact_state, release_force, in_contact = self.intent_policy.update_release_contact_state(
            current_force=current_force,
            state=self._release_contact_state,
        )
        self._sync_release_contact_cache()
        return float(release_force), bool(in_contact)

    def _handle_release_phase(self, current_force, target_f0, dt):
        release_force, in_contact = self._update_release_contact_state(current_force)
        optimal_du, new_output, _ = self.intent_policy.release_command(
            last_output=self.last_output,
            current_force=release_force,
            target_f0=target_f0,
            dt=dt,
            output_limit=self.output_limit,
            max_velocity=self.max_velocity,
            contact_override=in_contact,
        )
        return self._apply_open_loop_phase(current_force, target_f0, optimal_du, new_output, was_releasing=True)

    def _update_observer(self, current_force: float, dt: float) -> None:
        """One-step disturbance observer update with bounded disturbance estimate."""

        if self.last_dU is None:
            self.F_est = float(current_force)
            self.d_est = 0.0
            return

        dt_eff = self._normalized_dt(dt)
        stiffness_est = self.k0 + (self.k1 * max(0.0, float(self.F_est)))
        f_model = float(self.F_est) + dt_eff * ((stiffness_est * float(self.last_dU)) + (float(self.d_est) / self.nominal_dt))
        meas_error = float(current_force) - f_model

        l_f_eff = self._dt_scaled_observer_gain(float(self.L_f), dt_eff)
        l_d_eff = self._dt_scaled_observer_gain(float(self.L_d), dt_eff)
        self.F_est = f_model + (l_f_eff * meas_error)

        disturbance_limit = max(0.05, float(self.observer_disturbance_limit))
        d_next = float(self.d_est) + (l_d_eff * meas_error)
        self.d_est = float(np.clip(d_next, -disturbance_limit, disturbance_limit))

    @staticmethod
    def _normalized_log_weight(raw_value: float, raw_min: float, raw_max: float, *, weight_min: float, weight_max: float) -> float:
        """Map a raw positive tuning value into a bounded log-domain effective weight."""

        raw_lo = float(max(1e-9, raw_min))
        raw_hi = float(max(raw_lo * 1.0001, raw_max))
        raw = float(np.clip(raw_value, raw_lo, raw_hi))

        raw_lo_log = float(np.log10(raw_lo))
        raw_hi_log = float(np.log10(raw_hi))
        raw_log = float(np.log10(raw))
        alpha = float((raw_log - raw_lo_log) / max(1e-9, (raw_hi_log - raw_lo_log)))
        alpha = float(np.clip(alpha, 0.0, 1.0))

        eff_lo = float(max(1e-6, weight_min))
        eff_hi = float(max(eff_lo * 1.0001, weight_max))
        eff_lo_log = float(np.log10(eff_lo))
        eff_hi_log = float(np.log10(eff_hi))
        return float(10.0 ** (eff_lo_log + alpha * (eff_hi_log - eff_lo_log)))

    def update(
        self,
        current_force: float,
        dt: float,
        z_accel: float = 0.0,
        target_force: Union[float, list, np.ndarray] = 1.5,
    ) -> float:
        """Solve one MPC step and return bounded control output."""

        if dt <= 0.0:
            return self.last_output
        dt_eff = self._normalized_dt(dt)

        self._sync_intent_policy()
        current_force = max(0.0, float(current_force))
        target_force_seq = self.intent_policy.normalize_target_sequence(target_force, self.N)
        target_f0 = float(target_force_seq[0])

        self.contact_mode = self._detect_contact_mode(current_force, dt)
        self._update_observer_gains_for_mode(self.contact_mode)

        phase = self.intent_policy.select_phase(current_force, target_f0)
        if phase == ForceControlPhase.PRECONTACT:
            return self._handle_precontact_phase(current_force, target_f0, dt)
        if phase == ForceControlPhase.RELEASE:
            return self._handle_release_phase(current_force, target_f0, dt)

        if self.was_releasing:
            self.was_releasing = False
            self.F_est = max(0.0, float(current_force))
            self.d_est = 0.0
            self.last_dU = 0.0

        self._update_observer(current_force, dt_eff)

        safe_mu = max(self.mu, 1e-6)
        calculated_slip = (self.m * (9.81 + z_accel)) / (2.0 * safe_mu)
        f_min_slip = min(calculated_slip, 4.0)
        base_f_req = f_min_slip * self.safety_margin

        f_ref_horizon = np.zeros(self.N)
        f_req_horizon = np.zeros(self.N)
        low_force_threshold = float(self.intent_policy.config.low_force_target_threshold)

        for k in range(self.N):
            if float(target_force_seq[k]) < low_force_threshold:
                f_ref_horizon[k] = float(target_force_seq[k])
                f_req_horizon[k] = 0.0
            else:
                f_ref_horizon[k] = max(float(target_force_seq[k]), base_f_req)
                f_req_horizon[k] = base_f_req

        max_du = float(max(0.0, self.max_velocity))

        self.opti.set_value(self.f_curr_p, float(self.F_est))
        self.opti.set_value(self.d_est_p, float(self.d_est))
        self.opti.set_value(self.f_ref_p, f_ref_horizon)
        self.opti.set_value(self.u_curr_p, float(self.last_output))
        self.opti.set_value(self.max_du_p, max_du)
        self.opti.set_value(self.dt_p, dt_eff)
        self.opti.set_value(self.min_f_p, f_req_horizon)

        force_context = float(
            np.max(
                np.abs(
                    np.concatenate(
                        [
                            np.asarray(f_ref_horizon, dtype=np.float64),
                            np.asarray([current_force, self.F_est, base_f_req], dtype=np.float64),
                        ]
                    )
                )
            )
        )
        force_err_scale = float(max(0.05, force_context))
        du_err_scale = float(max(1e-4, max_du))
        self.opti.set_value(self.force_err_scale_p, force_err_scale)
        self.opti.set_value(self.du_err_scale_p, du_err_scale)

        try:
            q_val = float(self.Q)
        except (TypeError, ValueError):
            q_val = float(control_defaults.DEFAULT_MPC_Q)
        q_val = float(max(control_defaults.MPC_Q_MIN, min(control_defaults.MPC_Q_MAX, q_val)))
        try:
            r_val = float(self.R)
        except (TypeError, ValueError):
            r_val = float(control_defaults.DEFAULT_MPC_R)
        r_val = float(max(control_defaults.MPC_R_MIN, min(control_defaults.MPC_R_MAX, r_val)))

        q_solver = self._normalized_log_weight(
            q_val,
            control_defaults.MPC_Q_MIN,
            control_defaults.MPC_Q_MAX,
            weight_min=0.1,
            weight_max=30.0,
        )
        r_solver = self._normalized_log_weight(
            r_val,
            control_defaults.MPC_R_MIN,
            control_defaults.MPC_R_MAX,
            weight_min=0.02,
            weight_max=120.0,
        )

        self.opti.set_value(self.q_p, q_solver)
        self.opti.set_value(self.r_p, r_solver)

        try:
            prev_du = self.opti.debug.value(self.dU)
            if isinstance(prev_du, np.ndarray) and len(prev_du) > 1:
                shifted_du = np.append(prev_du[1:], prev_du[-1])
            else:
                shifted_du = np.zeros(self.N)
            self.opti.set_initial(self.dU, shifted_du)
        except (RuntimeError, TypeError, ValueError):
            self.opti.set_initial(self.dU, np.zeros(self.N))

        try:
            sol = self.opti.solve()
            du_vals = np.array(sol.value(self.dU)).flatten()
            optimal_du = float(du_vals[0])
        except (RuntimeError, TypeError, ValueError, IndexError):
            fallback_err = float(f_ref_horizon[0] - current_force)
            optimal_du = float(np.clip(0.05 * fallback_err, -max_du, max_du))
            logger.debug("MPC solve failed, using proportional fallback (err=%.4f)", fallback_err)

        prev_output = float(self.last_output)
        raw_output = prev_output + float(optimal_du) * dt_eff
        bounded_output = float(np.clip(raw_output, -self.output_limit, self.output_limit))
        bounded_output = self.intent_policy.enforce_tracking_output_bounds(bounded_output, target_f0)

        applied_du = float(bounded_output - prev_output)
        applied_du_rate = float(applied_du / max(1e-6, dt_eff))
        self.last_dU = applied_du_rate
        self.last_output = bounded_output

        self.last_error = float(f_ref_horizon[0] - current_force)
        self.last_p = float(applied_du_rate)
        self.last_i = float(self.d_est)
        self.last_d = float(current_force - self.F_est)
        self.last_total = float(self.last_output)

        return self.last_output

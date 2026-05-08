"""Mode-aware MPC force controller with CasADi QP solver and disturbance observer.

Role in runtime architecture:
    Provide constrained model-predictive force control with soft-contact mode
    detection, disturbance estimation, and reference-based stiffness linearization.
    Consumed by PhysicsThread via ControllerBase.update() each simulation tick.
Key collaborators:
    - ``robot_grasp.robotics.control.base.ControllerBase`` (shared ABC infrastructure)
    - ``robot_grasp.robotics.control.force_intent.ForceIntentPolicy`` (phase logic)
    - ``robot_grasp.robotics.control.defaults`` (gain bounds and observer constants)
Invariants and safety constraints:
    - Solver graph must be rebuilt whenever horizon or output_limit changes (signature check).
    - Warm-start multipliers are invalidated on solver mode switch or rebuild.
    - Fallback proportional control is always bounded when QP solve fails.
    - Compiled QP fast path produces numerically equivalent results to the Opti path.
"""


from __future__ import annotations

import collections
import logging
from enum import Enum

import casadi as ca
import numpy as np

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.control.base import ControllerBase
from robot_grasp.robotics.control.force_intent import ForceControlPhase
from . import defaults as control_defaults

logger = logging.getLogger(__name__)

__all__ = ["RobustGraspMPC"]

# Maximum number of compiled QP functions to cache across horizon changes.
_COMPILED_QP_CACHE_SIZE = 8


def _build_compiled_qp(
    N: int,
    output_limit: float,
    k0: float,
    k1: float,
    nominal_dt: float,
    optimization_mode: bool,
) -> tuple[ca.Function, int, int]:
    """Build a CasADi Function that assembles and solves the MPC QP directly via conic.

    Construct a parametric CasADi Function that takes plant/reference parameters,
    assembles the QP matrices (H, g, A), and calls qpOASES directly via ``ca.conic``.
    This bypasses the SQP NLP layer entirely, eliminating iterative overhead.

    Returns:
        Tuple of (qp_solve_function, n_decision_vars, n_constraints, n_params).
    """
    # Decision variables: dU (N) + F_pred (N+1) + slacks (3N: u-lo, u-hi, anti-slip)
    # Slacks soften the actuator-output and anti-slip constraints; the actual
    # actuator limit is hard-clamped post-solve, and anti-slip is a preference,
    # not a physical wall, so heavily penalised slacks keep the QP feasible
    # under saturation/contact-loss without distorting tracking when slack is
    # 0. Dynamics equality and dU slew bounds remain hard.
    n_x = 5 * N + 1

    # Parameters packed as a single vector
    n_params = 2 * N + 9
    p = ca.SX.sym("p", n_params)
    f_curr = p[0]
    d_est = p[1]
    f_ref = p[2: 2 + N]
    u_curr = p[2 + N]
    max_du = p[3 + N]
    dt_p = p[4 + N]
    min_f = p[5 + N: 5 + 2 * N]
    q_p = p[5 + 2 * N]
    r_p = p[6 + 2 * N]
    force_err_scale = p[7 + 2 * N]
    du_err_scale = p[8 + 2 * N]

    x = ca.SX.sym("x", n_x)
    dU = x[:N]
    F_pred = x[N: 2 * N + 1]
    s_u_lo = x[2 * N + 1: 3 * N + 1]
    s_u_hi = x[3 * N + 1: 4 * N + 1]
    s_slip = x[4 * N + 1: 5 * N + 1]

    # Slack penalties: linear dominates so slacks stay zero when feasible,
    # quadratic keeps the Hessian strictly PSD on slack rows for qpOASES.
    w_slack_lin = 1.0e3
    w_slack_quad = 1.0e1

    # Build cost (quadratic in x, parametric in p)
    cost = ca.SX(0.0)
    for k in range(N):
        stiffness_ref = k0 + k1 * f_ref[k]
        # stiffness_ref = k0 + k1*f_ref >= k0 = 800 >> 1.0, so fmax is a no-op.
        # Use direct division to keep the Hessian purely quadratic (no piecewise).
        d_u_s = -(d_est / nominal_dt) / stiffness_ref
        force_err_norm = (F_pred[k + 1] - f_ref[k]) / force_err_scale
        du_err_norm = (dU[k] - d_u_s) / du_err_scale
        cost += q_p * (force_err_norm ** 2) + r_p * (du_err_norm ** 2)
        cost += w_slack_lin * (s_u_lo[k] + s_u_hi[k] + s_slip[k])
        cost += w_slack_quad * (s_u_lo[k] ** 2 + s_u_hi[k] ** 2 + s_slip[k] ** 2)

    # Compute H and g from cost = 0.5 x^T H x + g^T x + const
    H_full = ca.hessian(cost, x)[0]
    g_full = ca.gradient(cost, x) - H_full @ x  # gradient at x=0

    # Build constraint matrix A such that lba <= A @ x <= uba
    # Constraints (slacks are non-negative via box bounds on x):
    # 1. F_pred[0] == f_curr                                           (equality)
    # 2. For k=0..N-1:
    #    a. F_pred[k+1] == F_pred[k] + dt*(stiffness*dU[k] + d_est/nom_dt)   (eq)
    #    b. u_curr + sum(dU[0..k]*dt) + s_u_lo[k] >= -output_limit          (soft)
    #    c. u_curr + sum(dU[0..k]*dt) - s_u_hi[k] <=  output_limit          (soft)
    #    d. F_pred[k+1] + s_slip[k] - min_f[k] >= 0                         (soft anti-slip)
    n_constraints = 1 + 4 * N
    g_constraints = []

    # Constraint 1: F_pred[0] - f_curr = 0
    g_constraints.append(F_pred[0])  # bounds will be [f_curr, f_curr]

    u_accum = u_curr
    for k in range(N):
        stiffness = k0 + k1 * f_ref[k]
        f_next = F_pred[k] + dt_p * (stiffness * dU[k] + (d_est / nominal_dt))
        # Equality: F_pred[k+1] - f_next = 0
        g_constraints.append(F_pred[k + 1] - f_next)

        # Cumulative output (soft, two rows: lower and upper with slack relief)
        u_accum = u_accum + dU[k] * dt_p
        g_constraints.append(u_accum + s_u_lo[k])  # >= -output_limit
        g_constraints.append(u_accum - s_u_hi[k])  # <=  output_limit

        # Soft anti-slip: F_pred[k+1] + s_slip[k] >= min_f[k]
        g_constraints.append(F_pred[k + 1] + s_slip[k])

    g_vec = ca.vertcat(*g_constraints)

    # Extract A matrix: g_vec is affine in x → g_vec = A @ x + b(p)
    A_mat = ca.jacobian(g_vec, x)
    b_vec = ca.substitute(g_vec, x, ca.SX.zeros(n_x))

    # Build constraint bounds as functions of parameters
    lba = ca.SX.zeros(n_constraints)
    uba = ca.SX.zeros(n_constraints)

    # Constraint 1: F_pred[0] == f_curr → A@x + b ∈ [f_curr, f_curr]
    # So lba = f_curr - b, uba = f_curr - b
    lba[0] = f_curr - b_vec[0]
    uba[0] = f_curr - b_vec[0]

    idx = 1
    for k in range(N):
        # Equality: 0 - b_vec[idx]
        lba[idx] = -b_vec[idx]
        uba[idx] = -b_vec[idx]
        idx += 1
        # u_accum + s_u_lo >= -output_limit  (s_u_lo >= 0 enforced via lbx)
        lba[idx] = -output_limit - b_vec[idx]
        uba[idx] = 1e9
        idx += 1
        # u_accum - s_u_hi <= output_limit
        lba[idx] = -1e9
        uba[idx] = output_limit - b_vec[idx]
        idx += 1
        # F_pred[k+1] + s_slip >= min_f[k]
        lba[idx] = min_f[k] - b_vec[idx]
        uba[idx] = 1e9
        idx += 1

    # Box constraints: dU bounded by max_du; F_pred unbounded; slacks >= 0.
    lbx = ca.SX.zeros(n_x)
    ubx = ca.SX.zeros(n_x)
    for k in range(N):
        lbx[k] = -max_du
        ubx[k] = max_du
    for k in range(N + 1):
        lbx[N + k] = -1e9
        ubx[N + k] = 1e9
    for k in range(3 * N):
        lbx[2 * N + 1 + k] = 0.0
        ubx[2 * N + 1 + k] = 1e9

    # Create CasADi Function that maps parameters → QP data
    # Use evaluate-at-zero for g (since H, g come from quadratic cost)
    g_at_zero = ca.substitute(g_full, x, ca.SX.zeros(n_x))

    qp_data_fn = ca.Function(
        "qp_data",
        [p],
        [H_full, g_at_zero, A_mat, lba, uba, lbx, ubx],
        ["p"],
        ["H", "g", "A", "lba", "uba", "lbx", "ubx"],
    )

    # Build the conic solver with fixed sparsity pattern
    # Evaluate once to get sparsity
    p_test = ca.DM.zeros(n_params)
    test_out = qp_data_fn(p=p_test)
    H_sp = ca.Sparsity(test_out["H"].sparsity())
    A_sp = ca.Sparsity(test_out["A"].sparsity())

    qp_opts: dict = {
        "printLevel": "none",
        "enableRegularisation": 1,
        "error_on_fail": False,
        "print_in": False,
        "print_out": False,
        "print_problem": False,
        "print_time": False,
    }
    if optimization_mode:
        qp_opts["nWSR"] = 100
        qp_opts["enableCholeskyRefactorisation"] = 1
    else:
        qp_opts["nWSR"] = 250

    conic_solver = ca.conic("mpc_conic", "qpoases", {"h": H_sp, "a": A_sp}, qp_opts)

    return qp_data_fn, conic_solver, n_x, n_constraints, n_params


# Module-level LRU cache for compiled QP solvers keyed by (N, output_limit, opt_mode).
_compiled_qp_cache: collections.OrderedDict[
    tuple[int, float, bool], tuple[ca.Function, ca.Function, int, int, int]
] = collections.OrderedDict()


def _get_compiled_qp(
    N: int,
    output_limit: float,
    k0: float,
    k1: float,
    nominal_dt: float,
    optimization_mode: bool,
) -> tuple[ca.Function, ca.Function, int, int, int]:
    """Retrieve or build a compiled QP from the module-level cache."""
    key = (N, output_limit, optimization_mode)
    if key in _compiled_qp_cache:
        _compiled_qp_cache.move_to_end(key)
        return _compiled_qp_cache[key]

    result = _build_compiled_qp(N, output_limit, k0, k1, nominal_dt, optimization_mode)
    _compiled_qp_cache[key] = result
    while len(_compiled_qp_cache) > _COMPILED_QP_CACHE_SIZE:
        _compiled_qp_cache.popitem(last=False)
    return result


def _invalidate_compiled_qp_cache(
    N: int | None = None,
    output_limit: float | None = None,
    optimization_mode: bool | None = None,
) -> None:
    """Evict cached compiled QP solvers to force fresh qpOASES instances.

    When called with specific parameters, only the matching key is removed.
    When called with no arguments, the entire cache is cleared.
    """
    if N is not None and output_limit is not None and optimization_mode is not None:
        key = (N, output_limit, optimization_mode)
        _compiled_qp_cache.pop(key, None)
    else:
        _compiled_qp_cache.clear()


class ContactMode(str, Enum):
    """Contact mode classification used for optional soft-contact adaptation."""

    RIGID = "rigid"
    SOFT_ELASTIC = "soft_elastic"
    NO_CONTACT = "no_contact"


class RobustGraspMPC(ControllerBase):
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
        super().__init__(output_limit=output_limit, max_velocity=max_velocity)

        self.m = block_mass
        self.mu = friction_coeff
        self.dt = dt
        self.nominal_dt = float(max(1e-4, dt))
        self.N = horizon
        self.safety_margin = safety_margin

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

        self.last_total = 0.0
        self.last_dU = None
        self.was_releasing = False

        self._optimization_solver_mode = False
        self._last_lam_g = None

        self.nominal_pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

        self.soft_contact_enable = bool(soft_contact_enable)
        self.soft_contact_force_rise_threshold = control_defaults.DEFAULT_MPC_SOFT_CONTACT_FORCE_RISE_THRESHOLD
        self.soft_contact_force_rise_hysteresis = 0.25 * self.soft_contact_force_rise_threshold
        self.soft_contact_confirm_steps = 3
        self.rigid_contact_confirm_steps = 2
        self.contact_mode = ContactMode.NO_CONTACT
        self._last_contact_force = None
        self._soft_contact_candidate_steps = 0
        self._rigid_contact_candidate_steps = 0

        self._solver_signature: tuple[int, float, bool] | None = None
        self._rebuild_solver()

        # Compiled QP fast-path state (populated on first optimization-mode solve).
        self._compiled_qp: ca.Function | None = None
        self._conic_solver: ca.Function | None = None
        self._compiled_n_x = 0
        self._compiled_n_g = 0
        self._compiled_n_p = 0
        self._compiled_x0: np.ndarray | None = None
        self._compiled_lam_a0: np.ndarray | None = None
        self._compiled_lam_x0: np.ndarray | None = None
        self._compiled_param_buf: np.ndarray | None = None
        self._cold_start = True  # First solve after build: skip warm-start multipliers

        # Q/R cache.
        self._cached_qr_key: tuple[float, float] | None = None
        self._cached_qr_val: tuple[float, float] | None = None

        # Pre-allocated horizon buffers (resized in _rebuild_solver).
        self._f_ref_buf = np.zeros(self.N, dtype=np.float64)
        self._f_req_buf = np.zeros(self.N, dtype=np.float64)

    def _rebuild_solver(self) -> None:
        """Build (or rebuild) the CasADi Opti QP graph and configure the solver.

        Stores a ``_solver_signature`` so callers can skip redundant rebuilds.
        Uses reference-based stiffness linearization so the problem is a proper QP.
        """

        self.opti = ca.Opti()

        self.dU = self.opti.variable(self.N)
        self.F_pred = self.opti.variable(self.N + 1)
        # Slacks for soft constraints (≥0). See _build_compiled_qp for rationale.
        self.s_u_lo = self.opti.variable(self.N)
        self.s_u_hi = self.opti.variable(self.N)
        self.s_slip = self.opti.variable(self.N)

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
        # Slack non-negativity
        for k in range(self.N):
            self.opti.subject_to(self.s_u_lo[k] >= 0)
            self.opti.subject_to(self.s_u_hi[k] >= 0)
            self.opti.subject_to(self.s_slip[k] >= 0)

        w_slack_lin = 1.0e3
        w_slack_quad = 1.0e1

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
            cost += w_slack_lin * (self.s_u_lo[k] + self.s_u_hi[k] + self.s_slip[k])
            cost += w_slack_quad * (self.s_u_lo[k] ** 2 + self.s_u_hi[k] ** 2 + self.s_slip[k] ** 2)

            self.opti.subject_to(self.dU[k] >= -self.max_du_p)
            self.opti.subject_to(self.dU[k] <= self.max_du_p)

            u_k = u_k + (self.dU[k] * self.dt_p)
            # Soft actuator-output bounds: hard clamp is enforced post-solve
            # (see step()), so in-QP relaxation is safe and avoids infeasibility
            # when the actuator saturates while anti-slip wants higher force.
            self.opti.subject_to(u_k + self.s_u_lo[k] >= -self.output_limit)
            self.opti.subject_to(u_k - self.s_u_hi[k] <= self.output_limit)

            # Soft anti-slip: preference, not a physical wall.
            self.opti.subject_to(self.F_pred[k + 1] + self.s_slip[k] >= self.min_f_p[k])

        self.opti.minimize(cost)

        p_opts = {"print_time": False}
        try:
            if self._optimization_solver_mode:
                s_opts_sqp: dict = {
                    "qpsol": "qpoases",
                    "print_header": False,
                    "print_iteration": False,
                    "print_status": False,
                    "print_time": False,
                    "max_iter": 10,
                    "qpsol_options": {
                        "printLevel": "none",
                        "nWSR": 100,
                        "enableCholeskyRefactorisation": 1,
                        "error_on_fail": False,
                        "print_in": False,
                        "print_out": False,
                        "print_problem": False,
                        "print_time": False,
                    },
                }
            else:
                s_opts_sqp: dict = {
                    "qpsol": "qpoases",
                    "print_header": False,
                    "print_iteration": False,
                    "print_status": False,
                    "print_time": False,
                    "max_iter": 20,
                    "qpsol_options": {
                        "printLevel": "none",
                        "nWSR": 250,
                        "error_on_fail": False,
                        "print_in": False,
                        "print_out": False,
                        "print_problem": False,
                        "print_time": False,
                    },
                }
            self.opti.solver("sqpmethod", s_opts_sqp)
        except (RuntimeError, ValueError):
            log_event(
                logger,
                logging.WARNING,
                "mpc.solver_fallback",
                "sqpmethod+qpOASES unavailable, falling back to IPOPT",
            )
            s_opts_ipopt: dict = {"max_iter": 100, "print_level": 0, "tol": 1e-3, "acceptable_tol": 1e-2}
            self.opti.solver("ipopt", p_opts, s_opts_ipopt)

        self._solver_signature = (self.N, self.output_limit, self._optimization_solver_mode)
        self._last_lam_g = None

        # Evict stale solver from module cache so qpOASES internal active-set
        # is rebuilt from scratch, preventing homotopy infeasibility from stale state.
        _invalidate_compiled_qp_cache(self.N, self.output_limit, self._optimization_solver_mode)

        # Rebuild compiled QP fast path and resize buffers.
        self._init_compiled_qp()
        self._cold_start = True
        self._f_ref_buf = np.zeros(self.N, dtype=np.float64)
        self._f_req_buf = np.zeros(self.N, dtype=np.float64)

    def update_solver_config(self, horizon: int | None = None, output_limit: float | None = None) -> None:
        """Rebuild the Opti graph only when horizon or output_limit actually changed."""

        if horizon is not None:
            self.N = int(horizon)
        if output_limit is not None:
            self.output_limit = float(output_limit)
        new_sig = (self.N, self.output_limit, self._optimization_solver_mode)
        if new_sig != self._solver_signature:
            self._rebuild_solver()

    def _init_compiled_qp(self) -> None:
        """Build or retrieve the compiled QP solver and allocate fixed-size buffers."""

        try:
            qp_data_fn, conic_solver, n_x, n_g, n_p = _get_compiled_qp(
                self.N,
                self.output_limit,
                self.k0,
                self.k1,
                self.nominal_dt,
                self._optimization_solver_mode,
            )
        except (RuntimeError, ValueError, MemoryError):
            log_event(
                logger,
                logging.WARNING,
                "mpc.compiled_qp_build_failed",
                "compiled QP build failed for N=%d, falling back to Opti" % self.N,
            )
            self._compiled_qp = None
            self._conic_solver = None
            return

        self._compiled_qp = qp_data_fn
        self._conic_solver = conic_solver
        self._compiled_n_x = n_x
        self._compiled_n_g = n_g
        self._compiled_n_p = n_p

        self._compiled_x0 = np.zeros(n_x, dtype=np.float64)
        self._compiled_lam_a0 = np.zeros(n_g, dtype=np.float64)
        self._compiled_lam_x0 = np.zeros(n_x, dtype=np.float64)
        self._compiled_param_buf = np.zeros(n_p, dtype=np.float64)

    def _solve_compiled(
        self,
        f_ref_horizon: np.ndarray,
        f_req_horizon: np.ndarray,
        dt_eff: float,
        max_du: float,
        current_force: float,
        q_solver: float,
        r_solver: float,
        force_err_scale: float,
        du_err_scale: float,
    ) -> float:
        """Solve one MPC step using the direct conic QP solver.

        Returns:
            The optimal first control increment (dU[0]).
        """
        # Defensive signature guard: if N / output_limit / optimization_mode
        # have drifted from the values used to build the compiled QP (e.g. a
        # caller mutated ``self.N`` directly instead of going through
        # ``update_solver_config``), the cached graph and warm-start buffers
        # are stale and the solver would return a solution for the wrong
        # horizon. Rebuild and force a cold start before solving.
        current_sig = (self.N, self.output_limit, self._optimization_solver_mode)
        if current_sig != self._solver_signature:
            log_event(
                logger,
                logging.WARNING,
                "mpc.signature_drift",
                "compiled QP signature drift detected (have=%s, want=%s); rebuilding"
                % (self._solver_signature, current_sig),
            )
            self._rebuild_solver()

        N = self.N

        # Pack parameters into pre-allocated buffer.
        p = self._compiled_param_buf
        p[0] = float(self.F_est)
        p[1] = float(self.d_est)
        p[2: 2 + N] = f_ref_horizon
        p[2 + N] = float(self.last_output)
        p[3 + N] = max_du
        p[4 + N] = dt_eff
        p[5 + N: 5 + 2 * N] = f_req_horizon
        p[5 + 2 * N] = q_solver
        p[6 + 2 * N] = r_solver
        p[7 + 2 * N] = force_err_scale
        p[8 + 2 * N] = du_err_scale

        # Evaluate QP data from parameters.
        qp_data = self._compiled_qp(p=p)
        H = qp_data["H"]
        g_vec = qp_data["g"]
        A = qp_data["A"]
        lba = qp_data["lba"]
        uba = qp_data["uba"]
        lbx = qp_data["lbx"]
        ubx = qp_data["ubx"]

        # Warm-start: shift previous solution forward by one step.
        x0 = self._compiled_x0
        prev_du = x0[:N].copy()
        if N > 1:
            x0[:N - 1] = prev_du[1:]
            x0[N - 1] = prev_du[-1]
        # F_pred: shift [F0, F1, ..., FN] → [F_est, F2, F3, ..., FN, FN]
        prev_f = x0[N: 2 * N + 1].copy()
        x0[N] = float(self.F_est)
        if N >= 2:
            x0[N + 1: 2 * N] = prev_f[2: N + 1]
        x0[2 * N] = prev_f[N] if prev_f.shape[0] > N else float(self.F_est)
        # Reset slacks to 0 each step; the QP will reactivate them only if needed.
        x0[2 * N + 1:] = 0.0

        # Clamp x0 to current bounds (dU to [-max_du, max_du], F_pred unbounded,
        # slacks already zero ≥ 0).
        np.clip(x0[:N], -max_du, max_du, out=x0[:N])

        # On cold start (first solve after rebuild), zero multipliers to avoid
        # homotopy infeasibility from stale active-set / mismatched constraint structure.
        if self._cold_start:
            self._compiled_lam_a0[:] = 0.0
            self._compiled_lam_x0[:] = 0.0

        sol = self._conic_solver(
            h=H,
            g=g_vec,
            a=A,
            lba=lba,
            uba=uba,
            lbx=lbx,
            ubx=ubx,
            x0=x0,
            lam_a0=self._compiled_lam_a0,
            lam_x0=self._compiled_lam_x0,
        )

        # With error_on_fail disabled the solver reports failure via stats()
        # rather than raising. Convert to RuntimeError so the caller's fallback
        # path runs and the warm-start state gets reset.
        if not self._conic_solver.stats().get("success", True):
            raise RuntimeError("qpOASES reported infeasible/failed solve")

        # Cache solution for next warm-start (use .elements() for fast DM -> list).
        self._compiled_x0[:] = sol["x"].elements()
        self._compiled_lam_a0[:] = sol["lam_a"].elements()
        self._compiled_lam_x0[:] = sol["lam_x"].elements()
        self._cold_start = False

        return float(self._compiled_x0[0])

    def configure_for_optimization(self, enabled: bool) -> None:
        """Activate or deactivate optimization-tuned solver strategy.

        When *enabled*, the SQP/qpOASES solver uses reduced iteration limits
        and incremental Cholesky refactorisation for faster QP convergence.
        Force-control outputs remain bounded by ``output_limit`` regardless
        of solver configuration (invariant #2).

        Args:
            enabled: ``True`` to activate optimization solver mode.
        """
        new_mode = bool(enabled)
        if new_mode == self._optimization_solver_mode:
            return
        self._optimization_solver_mode = new_mode
        self._last_lam_g = None
        self._rebuild_solver()
        log_event(
            logger,
            logging.INFO,
            "mpc.optimization_solver_mode",
            "optimization solver mode %s" % ("enabled" if new_mode else "disabled"),
        )

    def seed_observer_state(self, current_force: float) -> None:
        """Seed observer and output state from actual physics after a rebuild.

        Call this after ``init_controllers()`` to align the MPC internal state
        with the current physics force, preventing infeasible QPs caused by
        stale F_est=0 conflicting with non-zero initial measurements.

        Args:
            current_force: Current contact force from the physics simulation.
        """
        self.F_est = max(0.0, float(current_force))
        self.d_est = 0.0
        self.last_dU = None
        self.last_total = 0.0
        # Reset compiled-QP warm-start so qpOASES doesn't homotopy from the
        # previous episode's active set into incompatible new parameters
        # (root cause of "Premature homotopy termination because QP is infeasible"
        # during CMA-ES batches).
        if self._compiled_x0 is not None:
            self._compiled_x0[:] = 0.0
        if self._compiled_lam_a0 is not None:
            self._compiled_lam_a0[:] = 0.0
        if self._compiled_lam_x0 is not None:
            self._compiled_lam_x0[:] = 0.0
        self._cold_start = True
        self._last_lam_g = None
        # Evict the cached qpOASES instance so the next solve gets a fresh
        # active-set free of cross-episode state. The next call to
        # _init_compiled_qp (or the first solve via _get_compiled_qp) will
        # rebuild it.
        _invalidate_compiled_qp_cache(self.N, self.output_limit, self._optimization_solver_mode)
        self._init_compiled_qp()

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
        self.pre_contact_velocity_scale = float(self.nominal_pre_contact_velocity_scale)
        self.intent_policy.config.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

    def _set_release_observer_state(self, current_force: float) -> None:
        """Reset observer state when leaving closed-loop tracking."""

        self.F_est = max(0.0, float(current_force))
        self.d_est = 0.0

    def _normalized_dt(self, dt: float) -> float:
        """Clamp runtime dt to a stable range around the nominal controller dt."""

        nominal_dt = float(max(1e-4, self.dt))
        return max(0.25 * nominal_dt, min(4.0 * nominal_dt, float(dt)))

    def _dt_scaled_observer_gain(self, nominal_gain: float, dt: float) -> float:
        """Map nominal per-step gain to the current dt while preserving observer bandwidth."""

        dt_nom = float(max(1e-4, self.dt))
        dt_eff = float(max(1e-6, dt))
        g_nom = max(0.0, min(0.999999, float(nominal_gain)))
        # Preserve continuous-time equivalent pole when dt changes.
        return float(1.0 - ((1.0 - g_nom) ** (dt_eff / dt_nom)))

    def _apply_open_loop_phase(self, current_force: float, target_f0: float, command_du: float, new_output: float, was_releasing: bool) -> float:
        """Record bookkeeping for an open-loop phase and return clamped output."""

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

    def _handle_precontact_phase(self, current_force: float, target_f0: float, dt: float) -> float:
        """Delegate pre-contact open-loop command to the intent policy."""

        command_du, new_output = self.intent_policy.precontact_command(
            last_output=self.last_output,
            target_f0=target_f0,
            dt=dt,
            output_limit=self.output_limit,
            max_velocity=self.max_velocity,
        )
        return self._apply_open_loop_phase(current_force, target_f0, command_du, new_output, was_releasing=False)

    def _handle_release_phase(self, current_force: float, target_f0: float, dt: float) -> float:
        """Delegate release/open command to the intent policy with contact gating."""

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
        self.d_est = max(-disturbance_limit, min(disturbance_limit, d_next))

    @staticmethod
    def _normalized_log_weight(raw_value: float, raw_min: float, raw_max: float, *, weight_min: float, weight_max: float) -> float:
        """Map a raw positive tuning value into a bounded log-domain effective weight."""
        import math

        raw_lo = max(1e-9, float(raw_min))
        raw_hi = max(raw_lo * 1.0001, float(raw_max))
        raw = max(raw_lo, min(raw_hi, float(raw_value)))

        raw_lo_log = math.log10(raw_lo)
        raw_hi_log = math.log10(raw_hi)
        raw_log = math.log10(raw)
        denom = raw_hi_log - raw_lo_log
        alpha = max(0.0, min(1.0, (raw_log - raw_lo_log) / denom)) if denom > 1e-9 else 0.0

        eff_lo = max(1e-6, float(weight_min))
        eff_hi = max(eff_lo * 1.0001, float(weight_max))
        eff_lo_log = math.log10(eff_lo)
        eff_hi_log = math.log10(eff_hi)
        return 10.0 ** (eff_lo_log + alpha * (eff_hi_log - eff_lo_log))

    def update(
        self,
        current_force: float,
        dt: float,
        z_accel: float = 0.0,
        target_force: float | list | np.ndarray = 1.5,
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
        # Clamp to non-negative: negative slip-floor is meaningless (downward
        # net acceleration just means no grip is required). Cap above for sane
        # tracking horizons.
        f_min_slip = float(min(max(calculated_slip, 0.0), 4.0))
        base_f_req = f_min_slip * self.safety_margin

        f_ref_horizon = self._f_ref_buf
        f_req_horizon = self._f_req_buf
        low_force_threshold = float(self.intent_policy.config.low_force_target_threshold)

        # Vectorized horizon fill.
        targets_n = target_force_seq[:self.N]
        low_mask = targets_n < low_force_threshold
        f_ref_horizon[:] = np.where(low_mask, targets_n, np.maximum(targets_n, base_f_req))
        f_req_horizon[:] = np.where(low_mask, 0.0, base_f_req)

        max_du = float(max(0.0, self.max_velocity))

        # Compute error normalization scales.
        force_context = float(
            max(
                abs(current_force),
                abs(self.F_est),
                abs(base_f_req),
                float(np.abs(f_ref_horizon).max()),
            )
        )
        force_err_scale = float(max(0.05, force_context))
        du_err_scale = float(max(1e-4, max_du))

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

        # Cached Q/R computation.
        qr_key = (q_val, r_val)
        if self._cached_qr_key == qr_key and self._cached_qr_val is not None:
            q_solver, r_solver = self._cached_qr_val
        else:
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
            self._cached_qr_key = qr_key
            self._cached_qr_val = (q_solver, r_solver)

        # --- Fast path: direct conic QP solver (optimization mode) ---
        if self._optimization_solver_mode and self._compiled_qp is not None and self._conic_solver is not None:
            try:
                optimal_du = self._solve_compiled(
                    f_ref_horizon,
                    f_req_horizon,
                    dt_eff,
                    max_du,
                    current_force,
                    q_solver,
                    r_solver,
                    force_err_scale,
                    du_err_scale,
                )
            except (RuntimeError, TypeError, ValueError, IndexError):
                fallback_err = float(f_ref_horizon[0] - current_force)
                optimal_du = float(np.clip(0.05 * fallback_err, -max_du, max_du))
                logger.debug("Compiled MPC solve failed, using proportional fallback (err=%.4f)", fallback_err)
                self._last_lam_g = None
                # Cold-start AND zero the primal warm-start so the next solve
                # doesn't carry forward an infeasible guess that triggered this
                # failure. Also evict the qpOASES instance so its internal
                # active-set is rebuilt from scratch.
                if self._compiled_x0 is not None:
                    self._compiled_x0[:] = 0.0
                if self._compiled_lam_a0 is not None:
                    self._compiled_lam_a0[:] = 0.0
                if self._compiled_lam_x0 is not None:
                    self._compiled_lam_x0[:] = 0.0
                self._cold_start = True
                _invalidate_compiled_qp_cache(self.N, self.output_limit, self._optimization_solver_mode)
                self._init_compiled_qp()
        else:
            # --- Standard path: CasADi Opti solver (UI mode) ---
            self.opti.set_value(self.f_curr_p, float(self.F_est))
            self.opti.set_value(self.d_est_p, float(self.d_est))
            self.opti.set_value(self.f_ref_p, f_ref_horizon)
            self.opti.set_value(self.u_curr_p, float(self.last_output))
            self.opti.set_value(self.max_du_p, max_du)
            self.opti.set_value(self.dt_p, dt_eff)
            self.opti.set_value(self.min_f_p, f_req_horizon)
            self.opti.set_value(self.force_err_scale_p, force_err_scale)
            self.opti.set_value(self.du_err_scale_p, du_err_scale)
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

            # Warm-start F_pred from shifted previous solution.
            try:
                prev_f = self.opti.debug.value(self.F_pred)
                if isinstance(prev_f, np.ndarray) and len(prev_f) > 1:
                    shifted_f = np.append(prev_f[1:], prev_f[-1])
                else:
                    shifted_f = np.full(self.N + 1, float(self.F_est))
                shifted_f[0] = float(self.F_est)
                self.opti.set_initial(self.F_pred, shifted_f)
            except (RuntimeError, TypeError, ValueError):
                self.opti.set_initial(self.F_pred, np.full(self.N + 1, float(self.F_est)))

            # Warm-start constraint multipliers from previous solution.
            if self._last_lam_g is not None:
                try:
                    self.opti.set_initial(self.opti.lam_g, self._last_lam_g)
                except (RuntimeError, TypeError, ValueError):
                    pass

            try:
                sol = self.opti.solve()
                du_vals = np.array(sol.value(self.dU)).flatten()
                optimal_du = float(du_vals[0])
                try:
                    self._last_lam_g = np.array(sol.value(self.opti.lam_g)).flatten()
                except (RuntimeError, TypeError, ValueError):
                    self._last_lam_g = None
            except (RuntimeError, TypeError, ValueError, IndexError):
                fallback_err = float(f_ref_horizon[0] - current_force)
                optimal_du = float(np.clip(0.05 * fallback_err, -max_du, max_du))
                logger.debug("MPC solve failed, using proportional fallback (err=%.4f)", fallback_err)
                self._last_lam_g = None

        prev_output = float(self.last_output)
        raw_output = prev_output + float(optimal_du) * dt_eff
        bounded_output = max(-self.output_limit, min(self.output_limit, raw_output))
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

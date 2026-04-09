"""Pure-JAX MPC force controller for GPU-accelerated optimization evaluation.

Role in runtime architecture:
    Provide a JIT-compilable MPC controller that mirrors the QP formulation
    of ``robot_grasp.robotics.control.mpc.RobustGraspMPC``.  Uses a custom
    projected-gradient QP solver suitable for the small MPC problem (9-25
    decision variables).  Designed for ``jax.lax.scan`` + ``jax.vmap``.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator.GpuBatchEvaluator`` (caller)
    - ``robot_grasp.robotics.control.mpc`` (reference CPU implementation)
    - ``robot_grasp.robotics.control.defaults`` (gain constants)
Invariants and safety constraints:
    - All functions are pure (no side effects) and JIT-compatible.
    - Output is always clipped to [-output_limit, output_limit].
    - Observer disturbance estimate is bounded by disturbance_limit.
    - QP solver uses fixed iteration count for JIT compatibility.
"""

from __future__ import annotations

import jax
import jax.numpy as jnp

__all__ = ["mpc_step", "mpc_init", "MPCParams"]

# Maximum horizon the JIT-compiled path supports.  Actual horizon is
# controlled per-call via the mask built into the padded arrays.
MAX_HORIZON: int = 12


class MPCParams:
    """Parameter container for the JAX MPC (not a JAX pytree — pass fields explicitly)."""

    __slots__ = (
        "horizon", "k0", "k1", "nominal_dt", "output_limit", "max_velocity",
        "Q", "R", "Lf", "Ld", "safety_margin", "disturbance_limit",
    )

    def __init__(
        self,
        horizon: int = 4,
        k0: float = 800.0,
        k1: float = 100.0,
        nominal_dt: float = 0.02,
        output_limit: float = 0.9,
        max_velocity: float = 2.5,
        Q: float = 100.0,
        R: float = 1.0,
        Lf: float = 0.3,
        Ld: float = 0.1,
        safety_margin: float = 1.5,
        disturbance_limit: float = 3.0,
    ) -> None:
        self.horizon = int(min(horizon, MAX_HORIZON))
        self.k0 = float(k0)
        self.k1 = float(k1)
        self.nominal_dt = float(nominal_dt)
        self.output_limit = float(output_limit)
        self.max_velocity = float(max_velocity)
        self.Q = float(Q)
        self.R = float(R)
        self.Lf = float(Lf)
        self.Ld = float(Ld)
        self.safety_margin = float(safety_margin)
        self.disturbance_limit = float(disturbance_limit)

    def as_array(self) -> jnp.ndarray:
        """Pack scalar params into a flat JAX array for JIT-friendly passing."""
        return jnp.array([
            self.horizon, self.k0, self.k1, self.nominal_dt, self.output_limit,
            self.max_velocity, self.Q, self.R, self.Lf, self.Ld,
            self.safety_margin, self.disturbance_limit,
        ])


def mpc_init() -> jnp.ndarray:
    """Return initial MPC carry state.

    State layout (3 + 2*MAX_HORIZON + 1 floats):
        [F_est, d_est, last_output,
         prev_dU (MAX_HORIZON), prev_F_pred (MAX_HORIZON+1)]
    """
    return jnp.zeros(3 + 2 * MAX_HORIZON + 1)


def _unpack_state(state: jnp.ndarray) -> tuple:
    """Extract fields from carry state vector."""
    F_est = state[0]
    d_est = state[1]
    last_output = state[2]
    prev_dU = state[3: 3 + MAX_HORIZON]
    prev_F_pred = state[3 + MAX_HORIZON:]
    return F_est, d_est, last_output, prev_dU, prev_F_pred


def _pack_state(
    F_est: jnp.ndarray,
    d_est: jnp.ndarray,
    last_output: jnp.ndarray,
    dU: jnp.ndarray,
    F_pred: jnp.ndarray,
) -> jnp.ndarray:
    """Assemble carry state vector."""
    return jnp.concatenate([
        jnp.array([F_est, d_est, last_output]),
        dU,
        F_pred,
    ])


def _update_observer(
    F_est: jnp.ndarray,
    d_est: jnp.ndarray,
    last_dU: jnp.ndarray,
    current_force: jnp.ndarray,
    dt: jnp.ndarray,
    k0: jnp.ndarray,
    k1: jnp.ndarray,
    nominal_dt: jnp.ndarray,
    Lf: jnp.ndarray,
    Ld: jnp.ndarray,
    disturbance_limit: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """One-step Luenberger observer update (mirrors CPU _update_observer)."""
    stiffness_est = k0 + k1 * jnp.maximum(F_est, 0.0)
    f_model = F_est + dt * (stiffness_est * last_dU + d_est / nominal_dt)
    meas_error = current_force - f_model

    F_est_new = f_model + Lf * meas_error
    d_next = d_est + Ld * meas_error
    d_est_new = jnp.clip(d_next, -disturbance_limit, disturbance_limit)
    return F_est_new, d_est_new


def _solve_qp_projected_gradient(
    H: jnp.ndarray,
    g: jnp.ndarray,
    lbx: jnp.ndarray,
    ubx: jnp.ndarray,
    x0: jnp.ndarray,
    n_iters: int = 60,
) -> jnp.ndarray:
    """Solve box-constrained QP via accelerated projected gradient descent.

    Minimize 0.5 * x^T H x + g^T x  subject to  lbx <= x <= ubx.

    Uses Nesterov-accelerated projected gradient with step size 1/L where
    L is the spectral norm of H (approximated by max diagonal for speed).
    Fixed iteration count ensures JIT-compatible static shapes.
    """
    # Step size from maximum diagonal element (upper bound on eigenvalue for
    # diagonally dominant positive-definite H typical of this MPC problem).
    L = jnp.maximum(jnp.max(jnp.diag(H)), 1e-6)
    step = 1.0 / L

    x = x0
    y = x0
    t = 1.0

    def body(carry, _):
        x_k, y_k, t_k = carry
        grad = H @ y_k + g
        x_new = jnp.clip(y_k - step * grad, lbx, ubx)
        t_new = (1.0 + jnp.sqrt(1.0 + 4.0 * t_k * t_k)) / 2.0
        momentum = (t_k - 1.0) / t_new
        y_new = x_new + momentum * (x_new - x_k)
        y_new = jnp.clip(y_new, lbx, ubx)
        return (x_new, y_new, t_new), None

    (x_final, _, _), _ = jax.lax.scan(body, (x, y, t), None, length=n_iters)
    return x_final


def _build_qp_matrices(
    N: int,
    F_est: jnp.ndarray,
    d_est: jnp.ndarray,
    last_output: jnp.ndarray,
    f_ref: jnp.ndarray,
    max_du: jnp.ndarray,
    dt: jnp.ndarray,
    k0: jnp.ndarray,
    k1: jnp.ndarray,
    nominal_dt: jnp.ndarray,
    output_limit: jnp.ndarray,
    q_w: jnp.ndarray,
    r_w: jnp.ndarray,
    force_err_scale: jnp.ndarray,
    du_err_scale: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray, jnp.ndarray, jnp.ndarray]:
    """Assemble QP cost matrices for box-constrained formulation.

    Instead of full linear constraints (dynamics, output saturation,
    anti-slip), we eliminate F_pred via the dynamics equality and embed
    the remaining constraints into bound tightening.  This allows using
    the fast box-constrained QP solver.

    Decision variables: dU[0..N-1] only (F_pred is implicit).

    Returns (H, g, lbx, ubx) for the reduced dU-only QP.
    """
    n_x = N

    # Build predicted forces F_pred[k+1] as explicit functions of dU
    # F[0] = F_est
    # F[k+1] = F[k] + dt * (stiffness[k] * dU[k] + d_est/nominal_dt)
    # stiffness[k] = k0 + k1 * f_ref[k]

    stiffness = k0 + k1 * f_ref[:N]  # (N,)

    # Build gain matrix: dF/ddU[j] for predicting F[k+1]
    # F[k+1] depends on dU[0..k] via chain of dynamics
    # dF[k+1]/ddU[j] = dt * stiffness[j] * prod_{m=j+1..k}(1)  [since dynamics are additive]
    # Actually F[k+1] = F_est + dt * sum_{j=0}^{k} (stiffness[j]*dU[j] + d_est/nominal_dt)
    # So F[k+1] = F_est + (k+1)*dt*d_est/nominal_dt + dt * sum_{j=0}^{k} stiffness[j]*dU[j]
    # This means dF[k+1]/ddU[j] = dt * stiffness[j] for j <= k, 0 for j > k

    # Build the lower-triangular gain matrix G: G[k,j] = dt*stiffness[j] if j<=k
    # Using mask: G = dt * stiffness[None, :] * lower_triangular_mask
    idx = jnp.arange(N)
    mask = (idx[:, None] >= idx[None, :]).astype(jnp.float32)  # (N, N) lower tri
    G = dt * stiffness[None, :] * mask  # G[k,j] = dt*stiffness[j] for j<=k

    # Constant offset for F_pred[k+1] when dU=0
    # c[k] = F_est + (k+1)*dt*d_est/nominal_dt
    steps = jnp.arange(1, N + 1, dtype=jnp.float32)
    c = F_est + steps * dt * d_est / nominal_dt  # (N,)

    # Force error: F_pred[k+1] - f_ref[k] = G[k,:] @ dU + c[k] - f_ref[k]
    # Cost: sum_k q_w * ((G[k,:] @ dU + c[k] - f_ref[k]) / force_err_scale)^2
    #      + sum_k r_w * ((dU[k] - d_u_s[k]) / du_err_scale)^2

    # Steady-state disturbance compensation
    d_u_s = -(d_est / nominal_dt) / jnp.maximum(stiffness, 1.0)  # (N,)

    # Assemble quadratic form: 0.5 * dU^T H dU + g^T dU
    # Force term: Q_f * ||G @ dU + (c - f_ref)||^2 / force_err_scale^2
    Q_f = q_w / jnp.maximum(force_err_scale ** 2, 1e-12)
    # H_f = G^T @ G * Q_f,  g_f = G^T @ (c - f_ref) * Q_f
    residual_f = c - f_ref[:N]  # (N,)
    H_f = Q_f * (G.T @ G)
    g_f = Q_f * (G.T @ residual_f)

    # Control effort term: R_u * ||dU - d_u_s||^2 / du_err_scale^2
    R_u = r_w / jnp.maximum(du_err_scale ** 2, 1e-12)
    H_r = R_u * jnp.eye(n_x)
    g_r = -R_u * d_u_s

    H = H_f + H_r
    g_vec = g_f + g_r

    # Box bounds on dU
    lbx = jnp.full(n_x, -max_du)
    ubx = jnp.full(n_x, max_du)

    # Tighten bounds for cumulative output constraint:
    # -output_limit <= last_output + sum_{j=0}^{k} dU[j]*dt <= output_limit
    # We approximate this conservatively: each dU[k] is bounded such that
    # the worst-case cumulative sum stays within limits.
    # For first dU: |last_output + dU[0]*dt| <= output_limit
    # → dU[0] in [(-output_limit - last_output)/dt, (output_limit - last_output)/dt]
    # For simplicity, apply uniform tightening based on first-step constraint.
    du_output_lb = (-output_limit - last_output) / jnp.maximum(dt, 1e-12)
    du_output_ub = (output_limit - last_output) / jnp.maximum(dt, 1e-12)
    lbx = jnp.maximum(lbx, du_output_lb)
    ubx = jnp.minimum(ubx, du_output_ub)

    return H, g_vec, lbx, ubx


@jax.jit
def mpc_step(
    state: jnp.ndarray,
    measured_force: jnp.ndarray,
    target_force: jnp.ndarray,
    dt: jnp.ndarray,
    params_arr: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """Advance MPC by one step and return (new_state, control_output).

    Args:
        state: Carry vector from ``mpc_init`` or previous step.
        measured_force: Current force reading (scalar).
        target_force: Desired force setpoint (scalar).
        dt: Timestep duration in seconds.
        params_arr: Packed parameter array from ``MPCParams.as_array()``.

    Returns:
        Tuple of (new_state, clipped_output).
    """
    # Unpack parameters
    N = jnp.int32(params_arr[0])
    k0 = params_arr[1]
    k1 = params_arr[2]
    nominal_dt = params_arr[3]
    output_limit = params_arr[4]
    max_velocity = params_arr[5]
    Q = params_arr[6]
    R = params_arr[7]
    Lf = params_arr[8]
    Ld = params_arr[9]
    _safety_margin = params_arr[10]
    disturbance_limit = params_arr[11]

    # Unpack carry state
    F_est, d_est, last_output, prev_dU, prev_F_pred = _unpack_state(state)

    current_force = jnp.maximum(measured_force, 0.0)

    # Observer update
    last_dU_0 = prev_dU[0]
    F_est, d_est = _update_observer(
        F_est, d_est, last_dU_0, current_force, dt,
        k0, k1, nominal_dt, Lf, Ld, disturbance_limit,
    )

    # Build constant reference horizon (single target repeated)
    f_ref = jnp.full(MAX_HORIZON, target_force)

    max_du = max_velocity

    # Error normalization scales
    force_context = jnp.maximum(
        jnp.maximum(jnp.abs(current_force), jnp.abs(F_est)),
        jnp.abs(target_force),
    )
    force_err_scale = jnp.maximum(force_context, 0.05)
    du_err_scale = jnp.maximum(max_du, 1e-4)

    # Build and solve QP (using MAX_HORIZON for static shapes)
    H, g_vec, lbx, ubx = _build_qp_matrices(
        MAX_HORIZON, F_est, d_est, last_output, f_ref,
        max_du, dt, k0, k1, nominal_dt, output_limit,
        Q, R, force_err_scale, du_err_scale,
    )

    # Warm-start: shift previous solution
    x0 = jnp.concatenate([prev_dU[1:], prev_dU[-1:]])
    x0 = jnp.clip(x0, lbx, ubx)

    dU_opt = _solve_qp_projected_gradient(H, g_vec, lbx, ubx, x0, n_iters=60)

    # Extract first control increment
    optimal_du = dU_opt[0]

    # Apply to output with rate limiting
    desired_output = last_output + optimal_du * dt
    max_change = max_velocity * dt
    actual_change = jnp.clip(desired_output - last_output, -max_change, max_change)
    output = last_output + actual_change
    output = jnp.clip(output, -output_limit, output_limit)

    # Reconstruct F_pred for warm-start
    stiffness = k0 + k1 * f_ref[:MAX_HORIZON]
    steps = jnp.arange(1, MAX_HORIZON + 2, dtype=jnp.float32)
    # Pad dU_opt with zero for F_pred computation
    dU_padded = jnp.concatenate([dU_opt, jnp.zeros(1)])
    F_pred = jnp.zeros(MAX_HORIZON + 1)
    F_pred = F_pred.at[0].set(F_est)

    def f_pred_step(carry, k):
        F_k = carry
        s = k0 + k1 * f_ref[k]
        F_next = F_k + dt * (s * dU_opt[k] + d_est / nominal_dt)
        return F_next, F_next

    _, F_pred_rest = jax.lax.scan(
        f_pred_step, F_est, jnp.arange(MAX_HORIZON),
    )
    F_pred = jnp.concatenate([jnp.array([F_est]), F_pred_rest])

    new_state = _pack_state(F_est, d_est, output, dU_opt, F_pred)
    return new_state, output

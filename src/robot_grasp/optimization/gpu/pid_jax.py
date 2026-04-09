"""Pure-JAX PID controller for GPU-accelerated optimization evaluation.

Role in runtime architecture:
    Provide a JIT-compilable PID controller that mirrors the tracking-phase
    logic of ``robot_grasp.robotics.control.pid.SimplePIDForceController``.
    Designed for use inside ``jax.lax.scan`` loops with ``jax.vmap`` batching.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator.GpuBatchEvaluator`` (caller)
    - ``robot_grasp.robotics.control.pid`` (reference CPU implementation)
Invariants and safety constraints:
    - All functions are pure (no side effects) and JIT-compatible.
    - Output is always clipped to [-output_limit, output_limit].
    - Integral term is clamped to non-negative values matching CPU PID.
"""

from __future__ import annotations

import jax
import jax.numpy as jnp

__all__ = ["pid_step", "pid_init"]


def pid_init() -> jnp.ndarray:
    """Return initial PID carry state.

    State layout (5 floats):
        [integral, prev_error, last_output, last_d, filtered_measurement]
    """
    return jnp.zeros(5)


@jax.jit
def pid_step(
    state: jnp.ndarray,
    measured_force: jnp.ndarray,
    target_force: jnp.ndarray,
    dt: jnp.ndarray,
    kp: jnp.ndarray,
    ki: jnp.ndarray,
    kd: jnp.ndarray,
    output_limit: jnp.ndarray,
    max_velocity: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """Advance PID by one step and return (new_state, control_output).

    Mirrors the tracking-phase logic of the CPU PID controller.

    Args:
        state: Carry vector from ``pid_init`` or previous step.
        measured_force: Current force reading (scalar).
        target_force: Desired force setpoint (scalar).
        dt: Timestep duration in seconds.
        kp: Proportional gain.
        ki: Integral gain.
        kd: Derivative gain.
        output_limit: Symmetric output saturation bound.
        max_velocity: Maximum output change per second.

    Returns:
        Tuple of (new_state, clipped_output).
    """
    integral = state[0]
    prev_error = state[1]
    last_output = state[2]
    last_d = state[3]
    filtered_meas = state[4]

    measurement_alpha = 0.8
    derivative_alpha = 0.3

    current_force = jnp.maximum(measured_force, 0.0)

    # Low-pass on measurement
    filtered_meas = measurement_alpha * current_force + (1.0 - measurement_alpha) * filtered_meas

    error = target_force - filtered_meas

    # Proportional
    p = kp * error

    # Integral (non-negative, anti-windup)
    integral = jnp.maximum(integral + error * dt, 0.0)
    i_raw = ki * integral
    i = jnp.clip(i_raw, -output_limit, output_limit)
    integral = jnp.where(jnp.abs(ki) > 1e-12, jnp.maximum(i / ki, 0.0), integral)

    # Derivative with low-pass filter
    raw_d = (error - prev_error) / jnp.maximum(dt, 1e-12)
    prev_d = jnp.where(jnp.abs(kd) > 1e-12, last_d / kd, 0.0)
    filtered_d = derivative_alpha * raw_d + (1.0 - derivative_alpha) * prev_d
    d = kd * filtered_d

    # Rate-limited output
    desired_output = p + i + d
    max_change = max_velocity * dt
    desired_change = desired_output - last_output
    actual_change = jnp.clip(desired_change, -max_change, max_change)
    output = last_output + actual_change
    output = jnp.clip(output, -output_limit, output_limit)

    new_state = jnp.array([integral, error, output, d, filtered_meas])
    return new_state, output

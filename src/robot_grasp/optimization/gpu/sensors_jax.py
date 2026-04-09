"""Pure-JAX sensor model implementations for GPU-accelerated optimization.

Role in runtime architecture:
    Provide JIT-compilable sensor step functions that mirror the CPU sensor
    models in ``robot_grasp.robotics.sensing.models``.  Each function is
    designed for ``jax.lax.scan`` carry-state composition inside the GPU
    evaluator simulation loop.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator`` (caller, simulation loop)
    - ``robot_grasp.robotics.sensing.models`` (reference CPU implementations)
    - ``robot_grasp.robotics.sensing.constants`` (default parameter values)
Invariants and safety constraints:
    - All functions are pure (no side effects) and JIT-compatible.
    - Sensor outputs match CPU model behavior within float32 tolerance.
    - Output is always bounded when saturation is enabled.
"""

from __future__ import annotations

import jax
import jax.numpy as jnp

__all__ = [
    "ideal_init", "ideal_step",
    "p1_init", "p1_step", "pack_p1_params",
    "n1_init", "n1_step", "pack_n1_params",
    "a2_init", "a2_step", "pack_a2_params",
    "SENSOR_FAMILY_ID",
]

# Canonical sensor family IDs for dispatch
SENSOR_FAMILY_ID = {"IDEAL": 0, "P1": 1, "N1": 2, "A2": 3}


# ---------------------------------------------------------------------------
# IDEAL sensor -- pass-through with optional saturation clipping
# ---------------------------------------------------------------------------

def ideal_init() -> jnp.ndarray:
    """Return initial carry state for ideal sensor (1-element placeholder)."""
    return jnp.zeros(1)


def ideal_step(
    state: jnp.ndarray,
    ideal_force: jnp.ndarray,
    dt: jnp.ndarray,
    context: jnp.ndarray,
    params: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """Ideal sensor: clip force to [min, max] bounds.

    Args:
        state: Carry state (unused, 1-element placeholder).
        ideal_force: Raw force reading (scalar).
        dt: Timestep (unused).
        context: Contact context (unused).
        params: [min_force_n, max_force_n].
            Use -1e30 / 1e30 to indicate no clipping.

    Returns:
        Tuple of (unchanged state, clipped force reading).
    """
    min_f = params[0]
    max_f = params[1]
    reading = jnp.clip(ideal_force, min_f, max_f)
    return state, reading


def pack_ideal_params(
    min_force_n: float = -1e30,
    max_force_n: float = 1e30,
) -> jnp.ndarray:
    """Pack ideal sensor parameters into a flat JAX array."""
    return jnp.array([min_force_n, max_force_n], dtype=jnp.float32)


# ---------------------------------------------------------------------------
# P1 sensor -- passive mechanical with compliance filter and hysteresis
# ---------------------------------------------------------------------------

# P1 param indices
_P1_YOUNG = 0
_P1_COMP_REF = 1
_P1_REF_FREQ = 2
_P1_CONTACT_FREQ = 3
_P1_HYSTERESIS = 4
_P1_CEILING = 5
_P1_MIN_F = 6
_P1_MAX_F = 7
_P1_N_PARAMS = 8


def p1_init() -> jnp.ndarray:
    """Return initial carry state for P1 sensor: [prev_force, prev_sensed]."""
    return jnp.zeros(2)


def p1_step(
    state: jnp.ndarray,
    ideal_force: jnp.ndarray,
    dt: jnp.ndarray,
    context: jnp.ndarray,
    params: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """P1 passive mechanical sensor step.

    Mirrors ``PassiveMechanicalSensor.read`` from CPU models.py:
    soft saturation via tanh, direction-dependent hysteresis, first-order
    low-pass compliance filter.

    Args:
        state: [prev_force, prev_sensed].
        ideal_force: Raw force reading (scalar).
        dt: Timestep (unused by P1 -- alpha is frequency-derived).
        context: Contact context (unused by P1).
        params: Packed P1 parameters from ``pack_p1_params``.

    Returns:
        Tuple of (new_state, filtered sensed force).
    """
    prev_force = state[0]
    prev_sensed = state[1]

    young = params[_P1_YOUNG]
    comp_ref = params[_P1_COMP_REF]
    ref_freq = params[_P1_REF_FREQ]
    contact_freq = params[_P1_CONTACT_FREQ]
    hysteresis = params[_P1_HYSTERESIS]
    ceiling = params[_P1_CEILING]
    min_f = params[_P1_MIN_F]
    max_f = params[_P1_MAX_F]

    force_n = ideal_force

    # Soft saturation at material ceiling (tanh)
    force_n = jnp.where(
        ceiling > 0.0,
        ceiling * jnp.tanh(force_n / jnp.maximum(ceiling, 1e-12)),
        force_n,
    )

    # Compliance alpha from Young's modulus and contact frequency
    freq_scale = jnp.maximum(1e-6, contact_freq / jnp.maximum(ref_freq, 1e-6))
    effective_ref = comp_ref / freq_scale
    alpha = young / (young + effective_ref)

    # Direction-dependent hysteresis: reduce alpha during unloading
    alpha_eff = jnp.where(
        force_n < prev_force,
        alpha * (1.0 - hysteresis),
        alpha,
    )

    # First-order low-pass compliance filter
    sensed = alpha_eff * force_n + (1.0 - alpha_eff) * prev_sensed

    # Hard clip
    reading = jnp.clip(sensed, min_f, max_f)

    new_state = jnp.array([force_n, sensed])
    return new_state, reading


def pack_p1_params(
    young_modulus_pa: float = 3.2e4,
    compliance_reference_pa: float = 1.4e4,
    reference_frequency_hz: float = 500.0,
    contact_frequency_hz: float = 500.0,
    hysteresis_loss_fraction: float = 0.12,
    saturation_ceiling_n: float = 20.0,
    min_force_n: float = -1e30,
    max_force_n: float = 1e30,
) -> jnp.ndarray:
    """Pack P1 sensor parameters into a flat JAX array."""
    return jnp.array([
        young_modulus_pa, compliance_reference_pa,
        reference_frequency_hz, contact_frequency_hz,
        hysteresis_loss_fraction, saturation_ceiling_n,
        min_force_n, max_force_n,
    ], dtype=jnp.float32)


# ---------------------------------------------------------------------------
# N1 sensor -- analytical pneumatic with polynomial depth-to-voltage
# ---------------------------------------------------------------------------

# N1 param indices
_N1_STIFFNESS = 0
_N1_C0 = 1
_N1_C1 = 2
_N1_C2 = 3
_N1_VMIN = 4
_N1_VMAX = 5
_N1_CONSISTENCY = 6
_N1_BLEND = 7
_N1_TAU = 8
_N1_N_PARAMS = 9


def n1_init() -> jnp.ndarray:
    """Return initial carry state for N1 sensor: [last_depth_m, last_voltage]."""
    return jnp.zeros(2)


def n1_step(
    state: jnp.ndarray,
    ideal_force: jnp.ndarray,
    dt: jnp.ndarray,
    context: jnp.ndarray,
    params: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """N1 analytical pneumatic sensor step.

    Mirrors ``AnalyticalPneumaticSensor.read`` from CPU models.py:
    force-to-depth conversion, context depth blending, first-order depth
    dynamics, polynomial depth-to-voltage mapping with saturation.

    Args:
        state: [last_depth_m, last_voltage].
        ideal_force: Raw force reading (scalar, clipped non-negative).
        dt: Timestep in seconds.
        context: [compression_depth_m, contact_x, contact_y].
        params: Packed N1 parameters from ``pack_n1_params``.

    Returns:
        Tuple of (new_state, voltage reading).
    """
    last_depth_m = state[0]

    stiffness = params[_N1_STIFFNESS]
    c0 = params[_N1_C0]
    c1 = params[_N1_C1]
    c2 = params[_N1_C2]
    vmin = params[_N1_VMIN]
    vmax = params[_N1_VMAX]
    consistency = params[_N1_CONSISTENCY]
    blend = params[_N1_BLEND]
    tau = params[_N1_TAU]

    force_n = jnp.maximum(ideal_force, 0.0)
    force_depth_m = force_n / jnp.maximum(stiffness, 1e-6)

    # Context depth (compression_depth_m from MJX contact data)
    # When context depth is zero, fall back to force-derived depth
    # (mirrors CPU _coerce_depth_from_context with context=None)
    raw_context_depth = jnp.maximum(context[0], 0.0)
    context_depth_m = jnp.where(
        raw_context_depth > 0.0,
        raw_context_depth,
        force_depth_m,
    )

    # Bound context depth by consistency ratio when force-derived depth > 0
    depth_cap = force_depth_m * jnp.maximum(consistency, 1e-6)
    bounded_context = jnp.where(
        (force_depth_m > 0.0) & (consistency > 0.0),
        jnp.minimum(context_depth_m, depth_cap),
        context_depth_m,
    )

    # Target depth: blend force-anchored and contact-anchored
    target_depth_m = jnp.where(
        force_depth_m > 0.0,
        blend * force_depth_m + (1.0 - blend) * bounded_context,
        jnp.float32(0.0),
    )

    # First-order depth dynamics
    has_dynamics = (tau > 0.0) & (dt > 0.0)
    alpha_dyn = 1.0 - jnp.exp(-dt / jnp.maximum(tau, 1e-12))
    depth_m = jnp.where(
        has_dynamics,
        (1.0 - alpha_dyn) * last_depth_m + alpha_dyn * target_depth_m,
        target_depth_m,
    )
    depth_m = jnp.maximum(depth_m, 0.0)

    # Polynomial depth-to-voltage
    voltage = c0 + c1 * depth_m + c2 * depth_m * depth_m

    # Saturation clipping
    voltage = jnp.clip(voltage, vmin, vmax)

    new_state = jnp.array([depth_m, voltage])
    return new_state, voltage


def pack_n1_params(
    stiffness_n_per_m: float = 3000.0,
    voltage_bias_v: float = 0.0,
    voltage_gain_v_per_m: float = 3000.0,
    voltage_quadratic_v_per_m2: float = 0.0,
    min_voltage_v: float = 0.0,
    max_voltage_v: float = 1e30,
    depth_force_consistency_ratio: float = 1.05,
    depth_force_blend: float = 0.9,
    depth_dynamics_tau_s: float = 0.02,
) -> jnp.ndarray:
    """Pack N1 sensor parameters into a flat JAX array."""
    return jnp.array([
        stiffness_n_per_m, voltage_bias_v, voltage_gain_v_per_m,
        voltage_quadratic_v_per_m2, min_voltage_v, max_voltage_v,
        depth_force_consistency_ratio, depth_force_blend,
        depth_dynamics_tau_s,
    ], dtype=jnp.float32)


# ---------------------------------------------------------------------------
# A2 sensor -- surrogate MLP forward model
# ---------------------------------------------------------------------------

# A2 param indices
_A2_SCALE_XY = 0
_A2_SCALE_DEPTH = 1
_A2_OUTPUT_SCALE = 2
_A2_FORCE_TO_DEPTH = 3
_A2_MAX_FORCE = 4
_A2_MIN_SCALAR = 5
_A2_MAX_SCALAR = 6
_A2_OUTPUT_DIM = 7
_A2_N_PARAMS = 8

# Maximum supported MLP architecture for static JIT shapes
A2_MAX_LAYERS = 4
A2_MAX_WIDTH = 64


def a2_init() -> jnp.ndarray:
    """Return initial carry state for A2 sensor: [last_force_n]."""
    return jnp.zeros(1)


def _a2_forward_mlp(
    features: jnp.ndarray,
    weights: list[jnp.ndarray],
    biases: list[jnp.ndarray],
    output_scale: jnp.ndarray,
) -> jnp.ndarray:
    """Run forward MLP pass with tanh hidden activations.

    Args:
        features: Input feature vector (3,).
        weights: List of weight matrices for each layer.
        biases: List of bias vectors for each layer.
        output_scale: Scalar multiplier for final output.

    Returns:
        Scaled MLP output vector.
    """
    x = features
    n_layers = len(weights)
    for i in range(n_layers):
        x = x @ weights[i] + biases[i]
        if i < n_layers - 1:
            x = jnp.tanh(x)
    return output_scale * x


def _a2_scalarize_l2(signal: jnp.ndarray, output_dim: jnp.ndarray) -> jnp.ndarray:
    """L2 norm scalarization: norm(signal) / sqrt(dim)."""
    return jnp.linalg.norm(signal) / jnp.sqrt(jnp.maximum(output_dim, 1.0))


def a2_step(
    state: jnp.ndarray,
    ideal_force: jnp.ndarray,
    dt: jnp.ndarray,
    context: jnp.ndarray,
    params: jnp.ndarray,
    weights: list[jnp.ndarray],
    biases: list[jnp.ndarray],
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """A2 surrogate sensor step.

    Mirrors ``SurrogateSensor.read`` from CPU models.py:
    construct (x, y, depth) features, forward through MLP, scalarize
    via L2 norm.

    Args:
        state: [last_force_n].
        ideal_force: Raw force reading (scalar).
        dt: Timestep (unused).
        context: [compression_depth_m, contact_x, contact_y].
        params: Packed A2 parameters from ``pack_a2_params``.
        weights: List of JAX weight matrices per layer.
        biases: List of JAX bias vectors per layer.

    Returns:
        Tuple of (new_state, scalar sensor reading).
    """
    scale_xy = params[_A2_SCALE_XY]
    scale_depth = params[_A2_SCALE_DEPTH]
    output_scale = params[_A2_OUTPUT_SCALE]
    force_to_depth = params[_A2_FORCE_TO_DEPTH]
    max_force = params[_A2_MAX_FORCE]
    min_scalar = params[_A2_MIN_SCALAR]
    max_scalar = params[_A2_MAX_SCALAR]
    output_dim = params[_A2_OUTPUT_DIM]

    raw_force = jnp.maximum(ideal_force, 0.0)

    # Context: compression depth and surface XY
    depth_m = jnp.maximum(context[0], 0.0)
    contact_x = context[1]
    contact_y = context[2]

    # Fallback depth from force when context depth is zero
    fallback_depth = raw_force * force_to_depth
    depth_m = jnp.where(depth_m > 0.0, depth_m, fallback_depth)

    # Build scaled feature vector
    features = jnp.array([
        contact_x / jnp.maximum(scale_xy, 1e-6),
        contact_y / jnp.maximum(scale_xy, 1e-6),
        depth_m / jnp.maximum(scale_depth, 1e-6),
    ])

    # Forward MLP
    signal = _a2_forward_mlp(features, weights, biases, output_scale)

    # Scalarize via L2 norm
    reading = _a2_scalarize_l2(signal, output_dim)

    # Clip to saturation limits
    reading = jnp.clip(reading, min_scalar, max_scalar)

    new_state = jnp.array([raw_force])
    return new_state, reading


def pack_a2_params(
    input_scale_xy_m: float = 0.01,
    input_scale_depth_m: float = 0.004,
    output_scale: float = 1.0,
    force_to_depth_m_per_n: float = 3e-4,
    max_force_n: float = 20.0,
    min_scalar_output: float = -1e30,
    max_scalar_output: float = 1e30,
    output_dim: int = 32,
) -> jnp.ndarray:
    """Pack A2 sensor parameters into a flat JAX array."""
    return jnp.array([
        input_scale_xy_m, input_scale_depth_m, output_scale,
        force_to_depth_m_per_n, max_force_n,
        min_scalar_output, max_scalar_output, float(output_dim),
    ], dtype=jnp.float32)

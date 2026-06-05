"""Runtime module for robot_grasp.robotics.control.defaults.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""


from __future__ import annotations

import math
from copy import deepcopy

# Catalogs and enumerations
CONTROLLER_CATALOG = {
    "default_controller_type": "PID",
    "controller_type_items": ("PID", "MPC"),
    "controller_types": {"PID", "MPC"},
    "default_control_mode": "Force",
    "default_force_command_mode": "Closed-loop",
    "control_mode_items": ("Force", "Position"),
    "force_command_mode_items": ("Closed-loop",),
    "control_modes": {"Force", "Position"},
    "force_command_modes": {"Closed-loop"},
}

# Main high-level command defaults
COMMAND_DEFAULTS = {
    "target_force": 0.0,
    "position_target": 0.0,
    "lift_target": -0.035,
}

COMMAND_BOUNDS = {
    "lift_target": (-0.15, 0.10),
}

# PID tuning defaults and bounds
PID_DEFAULTS = {
    "kp": 0.02,
    "ki": 0.001,
    "kd": 0.002,
}

PID_BOUNDS = {
    "kp": (0.0, 0.5),
    "ki": (0.0, 0.2),
    "kd": (0.0, 0.1),
}

# MPC tuning defaults and bounds
MPC_DEFAULTS = {
    "dt": 0.02,
    "block_mass": 0.01,
    "friction_coeff": 1.0,
    "horizon": 4,
    "safety_margin": 1.5,
    "q": 100.0,
    "r": 1.0,
    "lf": 0.3,
    "ld": 0.1,
    "optimization_horizon_cap": 30,
}

MPC_BOUNDS = {
    "q": (1e-4, 10000.0),
    "r": (1e-4, 10000.0),
    "lf": (0.0, 1.0),
    "ld": (0.0, 0.2),
    "horizon": (2, 12),
    "optimization_horizon_cap": (5, 200),
}

# Runtime/controller limits
RUNTIME_CONTROLLER_LIMITS = {
    "out_limit": 0.9,
    "max_vel": 2.5,
}

# Controller input filtering and sampling cadence.
INPUT_FILTER_DEFAULTS = {
    "enabled": True,
    "method_items": ("lpf", "abg", "robust_lpf"),
    "default_method": "lpf",
    "pid_method": "lpf",
    "mpc_method": "abg",
    "pid_alpha": 0.2,
    "mpc_alpha": 0.8,
    "pid_beta": 0.10,
    "mpc_beta": 0.18,
    "pid_gamma": 0.01,
    "mpc_gamma": 0.02,
}

INPUT_FILTER_BOUNDS = {
    "alpha": (0.01, 1.0),
    "beta": (0.0, 1.0),
    "gamma": (0.0, 1.0),
}

CONTROLLER_SAMPLING_DEFAULTS = {
    "pid_hz": 75.0,
    "mpc_hz": 50.0,
}

CONTROLLER_SAMPLING_BOUNDS = {
    "rate_hz": (20, 120.0),
}

CONTROLLER_TYPE_RUNTIME_DEFAULTS = {
    "PID": {
        "sampling_rate_hz": CONTROLLER_SAMPLING_DEFAULTS["pid_hz"],
        "input_filter_method": INPUT_FILTER_DEFAULTS["pid_method"],
        "input_filter_alpha": INPUT_FILTER_DEFAULTS["pid_alpha"],
        "input_filter_beta": INPUT_FILTER_DEFAULTS["pid_beta"],
        "input_filter_gamma": INPUT_FILTER_DEFAULTS["pid_gamma"],
    },
    "MPC": {
        "sampling_rate_hz": CONTROLLER_SAMPLING_DEFAULTS["mpc_hz"],
        "input_filter_method": INPUT_FILTER_DEFAULTS["mpc_method"],
        "input_filter_alpha": INPUT_FILTER_DEFAULTS["mpc_alpha"],
        "input_filter_beta": INPUT_FILTER_DEFAULTS["mpc_beta"],
        "input_filter_gamma": INPUT_FILTER_DEFAULTS["mpc_gamma"],
    },
}

# Actuator topology defaults used when mapping force intent to gripper controls.
TOPOLOGY_DEFAULTS = {
    "prox_weight": 0.4,
    "dist_weight": 0.6,
    "balance_gain": 0.12,
    "cross_coupling": 0.05,
}

CONSTRUCTOR_FALLBACK_LIMITS = {
    "controller_output_limit": 0.5,
    "mpc_release_full_scale_force": 2.0,
}

# Force-intent shaping defaults
FORCE_INTENT_DEFAULTS = {
    "pre_contact_force_threshold": 0.05,
    "pre_contact_force_scale": 2.0,
    "pre_contact_velocity_scale": 1.0,
    "zero_target_touch_threshold": 0.01,
    "zero_target_release_open_ratio": 0.01,
    "release_target_threshold": -1e-6,
    "release_contact_threshold": 0.10,
    "release_contact_hysteresis": 0.02,
    "release_contact_confirm_steps": 3,
    "release_noise_force_floor": 0.04,
    "release_contact_filter_alpha": 0.35,
    "release_contact_velocity_scale": 0.35,
    "release_hold_nonnegative": True,
    "release_full_scale_force": 2.0,
    "release_base_open": 0.20,
    "release_extra_open": 0.50,
    "release_curve_gain": 2.5,
    "low_force_target_threshold": 0.10,
    "low_force_precontact_output_ratio": 0.3,
    "low_force_velocity_scale": 0.25,
    "observer_windup_target_threshold": 0.10,
    "observer_windup_force_threshold": 0.10,
    "open_loop_force_tolerance": 0.05,
}

# Observer/plant model defaults used by MPC
MPC_OBSERVER_DEFAULTS = {
    "k0": 800.0,
    "k1": 100.0,
    "disturbance_limit": 3.0,
    "soft_contact_force_rise_threshold": 0.05,
    "soft_contact_lf": 0.12,
    "soft_contact_ld": 0.04,
    "soft_contact_precontact_vel_scale": 0.6,
}


# Canonical grouped sections for discoverable access and export.
DEFAULTS_SECTIONS = {
    "catalog": CONTROLLER_CATALOG,
    "commands": COMMAND_DEFAULTS,
    "command_bounds": COMMAND_BOUNDS,
    "pid": PID_DEFAULTS,
    "pid_bounds": PID_BOUNDS,
    "mpc": MPC_DEFAULTS,
    "mpc_bounds": MPC_BOUNDS,
    "runtime_limits": RUNTIME_CONTROLLER_LIMITS,
    "input_filter": INPUT_FILTER_DEFAULTS,
    "input_filter_bounds": INPUT_FILTER_BOUNDS,
    "controller_sampling": CONTROLLER_SAMPLING_DEFAULTS,
    "controller_sampling_bounds": CONTROLLER_SAMPLING_BOUNDS,
    "controller_type_runtime": CONTROLLER_TYPE_RUNTIME_DEFAULTS,
    "topology": TOPOLOGY_DEFAULTS,
    "constructor_fallback_limits": CONSTRUCTOR_FALLBACK_LIMITS,
    "force_intent": FORCE_INTENT_DEFAULTS,
    "mpc_observer": MPC_OBSERVER_DEFAULTS,
}


def export_defaults() -> dict[str, object]:
    """Return a deep-copied snapshot of all controller defaults."""

    return {name: deepcopy(values) for name, values in DEFAULTS_SECTIONS.items()}


def default_tuning_for_controller(controller_type: str) -> dict[str, float]:
    """Return a tuning block that matches a controller type token."""

    token = str(controller_type or CONTROLLER_CATALOG["default_controller_type"]).strip().upper()
    if token == "MPC":
        return {
            "q": float(MPC_DEFAULTS["q"]),
            "r": float(MPC_DEFAULTS["r"]),
            "lf": float(MPC_DEFAULTS["lf"]),
            "ld": float(MPC_DEFAULTS["ld"]),
            "horizon": int(MPC_DEFAULTS["horizon"]),
        }
    return {
        "kp": float(PID_DEFAULTS["kp"]),
        "ki": float(PID_DEFAULTS["ki"]),
        "kd": float(PID_DEFAULTS["kd"]),
    }


# ---------------------------------------------------------------------------
# Explicit module-level constants derived from canonical section dicts
# ---------------------------------------------------------------------------

# Catalog constants
DEFAULT_CONTROLLER_TYPE: str = "PID"
CONTROLLER_TYPE_ITEMS: tuple[str, ...] = ("PID", "MPC")
CONTROLLER_TYPES: set[str] = {"PID", "MPC"}
DEFAULT_CONTROL_MODE: str = "Force"
DEFAULT_FORCE_COMMAND_MODE: str = "Closed-loop"
CONTROL_MODE_ITEMS: tuple[str, ...] = ("Force", "Position")
FORCE_COMMAND_MODE_ITEMS: tuple[str, ...] = ("Closed-loop",)
CONTROL_MODES: set[str] = {"Force", "Position"}
FORCE_COMMAND_MODES: set[str] = {"Closed-loop"}

# Command defaults
DEFAULT_TARGET_FORCE: float = 0.0
DEFAULT_POSITION_TARGET: float = 0.0
DEFAULT_LIFT_TARGET: float = -0.035

# Command bounds
DEFAULT_LIFT_TARGET_MIN: float = -0.15
DEFAULT_LIFT_TARGET_MAX: float = 0.10

# PID defaults
DEFAULT_PID_KP: float = 0.02
DEFAULT_PID_KI: float = 0.001
DEFAULT_PID_KD: float = 0.002

# PID bounds
DEFAULT_PID_KP_MIN: float = 0.0
DEFAULT_PID_KP_MAX: float = 0.5
DEFAULT_PID_KI_MIN: float = 0.0
DEFAULT_PID_KI_MAX: float = 0.2
DEFAULT_PID_KD_MIN: float = 0.0
DEFAULT_PID_KD_MAX: float = 0.1

# MPC defaults
DEFAULT_MPC_DT: float = 0.02
DEFAULT_MPC_BLOCK_MASS: float = 0.01
DEFAULT_MPC_FRICTION_COEFF: float = 1.0
DEFAULT_MPC_HORIZON: int = 4
DEFAULT_MPC_SAFETY_MARGIN: float = 1.5
DEFAULT_MPC_Q: float = 100.0
DEFAULT_MPC_R: float = 1.0
DEFAULT_MPC_LF: float = 0.3
DEFAULT_MPC_LD: float = 0.1
DEFAULT_OPTIMIZATION_MPC_HORIZON_CAP: int = 30

# MPC bounds
MPC_Q_MIN: float = 1e-4
MPC_Q_MAX: float = 10000.0
MPC_R_MIN: float = 1e-4
MPC_R_MAX: float = 10000.0
MPC_LF_MIN: float = 0.0
MPC_LF_MAX: float = 1.0
MPC_LD_MIN: float = 0.0
MPC_LD_MAX: float = 0.2
MPC_HORIZON_MIN: int = 2
MPC_HORIZON_MAX: int = 12
OPTIMIZATION_MPC_HORIZON_CAP_MIN: int = 5
OPTIMIZATION_MPC_HORIZON_CAP_MAX: int = 200

# Runtime limit aliases
DEFAULT_OUT_LIMIT: float = 0.9
DEFAULT_MAX_VEL: float = 2.5

# Input filter and sampling aliases
DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED: bool = True
CONTROLLER_INPUT_FILTER_METHOD_ITEMS: tuple[str, ...] = ("lpf", "abg", "robust_lpf")
CONTROLLER_INPUT_FILTER_METHODS: set[str] = set(CONTROLLER_INPUT_FILTER_METHOD_ITEMS)
DEFAULT_CONTROLLER_INPUT_FILTER_METHOD: str = "lpf"
DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD: str = "lpf"
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD: str = "abg"
DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA: float = 0.2
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA: float = 0.8
DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA: float = DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA
CONTROLLER_INPUT_FILTER_ALPHA_MIN: float = 0.01
CONTROLLER_INPUT_FILTER_ALPHA_MAX: float = 1.0
DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA: float = 0.10
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA: float = 0.18
DEFAULT_CONTROLLER_INPUT_FILTER_BETA: float = DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA
CONTROLLER_INPUT_FILTER_BETA_MIN: float = 0.0
CONTROLLER_INPUT_FILTER_BETA_MAX: float = 1.0
DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA: float = 0.01
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA: float = 0.02
DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA: float = DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA
CONTROLLER_INPUT_FILTER_GAMMA_MIN: float = 0.0
CONTROLLER_INPUT_FILTER_GAMMA_MAX: float = 1.0
DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ: float = 75.0
DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ: float = 50.0
DEFAULT_CONTROLLER_SAMPLING_RATE_HZ: float = DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ
CONTROLLER_SAMPLING_RATE_MIN_HZ: int = 20
CONTROLLER_SAMPLING_RATE_MAX_HZ: float = 120.0

# Topology aliases
DEFAULT_TOPOLOGY_PROX_WEIGHT: float = 0.4
DEFAULT_TOPOLOGY_DIST_WEIGHT: float = 0.6
DEFAULT_TOPOLOGY_BALANCE_GAIN: float = 0.12
DEFAULT_TOPOLOGY_CROSS_COUPLING: float = 0.05

# Constructor fallback aliases
DEFAULT_CONTROLLER_OUTPUT_LIMIT: float = 0.5
DEFAULT_MPC_RELEASE_FULL_SCALE_FORCE: float = 2.0

# Force-intent aliases
FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD: float = 0.05
FORCE_INTENT_PRE_CONTACT_FORCE_SCALE: float = 2.0
FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE: float = 1.0
PRE_CONTACT_VELOCITY_SCALE_MIN: float = 0.05
PRE_CONTACT_VELOCITY_SCALE_MAX: float = 2.0
FORCE_INTENT_ZERO_TARGET_TOUCH_THRESHOLD: float = 0.01
FORCE_INTENT_ZERO_TARGET_RELEASE_OPEN_RATIO: float = 0.01
FORCE_INTENT_RELEASE_TARGET_THRESHOLD: float = -1e-6
FORCE_INTENT_RELEASE_CONTACT_THRESHOLD: float = 0.10
FORCE_INTENT_RELEASE_CONTACT_HYSTERESIS: float = 0.02
FORCE_INTENT_RELEASE_CONTACT_CONFIRM_STEPS: int = 3
FORCE_INTENT_RELEASE_NOISE_FORCE_FLOOR: float = 0.04
FORCE_INTENT_RELEASE_CONTACT_FILTER_ALPHA: float = 0.35
FORCE_INTENT_RELEASE_CONTACT_VELOCITY_SCALE: float = 0.35
FORCE_INTENT_RELEASE_HOLD_NONNEGATIVE: bool = True
FORCE_INTENT_RELEASE_FULL_SCALE_FORCE: float = 2.0
FORCE_INTENT_RELEASE_BASE_OPEN: float = 0.20
FORCE_INTENT_RELEASE_EXTRA_OPEN: float = 0.50
FORCE_INTENT_RELEASE_CURVE_GAIN: float = 2.5
FORCE_INTENT_LOW_FORCE_TARGET_THRESHOLD: float = 0.10
FORCE_INTENT_LOW_FORCE_PRECONTACT_OUTPUT_RATIO: float = 0.3
FORCE_INTENT_LOW_FORCE_VELOCITY_SCALE: float = 0.25
FORCE_INTENT_OBSERVER_WINDUP_TARGET_THRESHOLD: float = 0.10
FORCE_INTENT_OBSERVER_WINDUP_FORCE_THRESHOLD: float = 0.10
FORCE_INTENT_OPEN_LOOP_FORCE_TOLERANCE: float = 0.05

# MPC observer aliases
DEFAULT_MPC_K0: float = 800.0
DEFAULT_MPC_K1: float = 100.0
DEFAULT_MPC_OBSERVER_DISTURBANCE_LIMIT: float = 3.0
DEFAULT_MPC_SOFT_CONTACT_FORCE_RISE_THRESHOLD: float = 0.05
DEFAULT_MPC_SOFT_CONTACT_LF: float = 0.12
DEFAULT_MPC_SOFT_CONTACT_LD: float = 0.04
DEFAULT_MPC_SOFT_CONTACT_PRECONTACT_VEL_SCALE: float = 0.6

CONTROLLER_TYPE_DEFAULTS = CONTROLLER_TYPE_RUNTIME_DEFAULTS


# Common aggregate aliases (composites that are not auto-derivable)
DEFAULT_LIFT_BOUNDS = tuple(COMMAND_BOUNDS["lift_target"])
DEFAULT_PID_GAIN_BOUNDS = {
    "kp": tuple(PID_BOUNDS["kp"]),
    "ki": tuple(PID_BOUNDS["ki"]),
    "kd": tuple(PID_BOUNDS["kd"]),
}

# MPC log10 slider-space bounds (used by UI slider conversions).
MPC_Q_LOG10_MIN: float = math.log10(MPC_Q_MIN)
MPC_Q_LOG10_MAX: float = math.log10(MPC_Q_MAX)
MPC_R_LOG10_MIN: float = math.log10(MPC_R_MIN)
MPC_R_LOG10_MAX: float = math.log10(MPC_R_MAX)


def mpc_r_to_log10(value) -> float:
    """Convert a linear R value to clamped log10 slider space."""

    try:
        linear = float(value)
    except (TypeError, ValueError):
        linear = float(DEFAULT_MPC_R)
    linear = max(float(MPC_R_MIN), min(float(MPC_R_MAX), linear))
    return float(math.log10(linear))


def mpc_r_from_log10(log10_value) -> float:
    """Convert a log10 slider value to clamped linear R."""

    try:
        slider = float(log10_value)
    except (TypeError, ValueError):
        slider = float(mpc_r_to_log10(DEFAULT_MPC_R))
    slider = max(float(MPC_R_LOG10_MIN), min(float(MPC_R_LOG10_MAX), slider))
    linear = 10.0 ** slider
    return float(max(float(MPC_R_MIN), min(float(MPC_R_MAX), linear)))


def mpc_q_to_log10(value) -> float:
    """Convert a linear Q value to clamped log10 slider space."""

    try:
        linear = float(value)
    except (TypeError, ValueError):
        linear = float(DEFAULT_MPC_Q)
    linear = max(float(MPC_Q_MIN), min(float(MPC_Q_MAX), linear))
    return float(math.log10(linear))


def mpc_q_from_log10(log10_value) -> float:
    """Convert a log10 slider value to clamped linear Q."""

    try:
        slider = float(log10_value)
    except (TypeError, ValueError):
        slider = float(mpc_q_to_log10(DEFAULT_MPC_Q))
    slider = max(float(MPC_Q_LOG10_MIN), min(float(MPC_Q_LOG10_MAX), slider))
    linear = 10.0 ** slider
    return float(max(float(MPC_Q_MIN), min(float(MPC_Q_MAX), linear)))


def canonical_force_command_mode(mode_name: str) -> str:
    """Return canonical runtime force-command mode token."""

    token = str(mode_name or DEFAULT_FORCE_COMMAND_MODE).strip()
    if token in FORCE_COMMAND_MODES:
        return token
    normalized = token.lower().replace("_", "-").replace(" ", "-")
    if normalized == "closed-loop":
        return DEFAULT_FORCE_COMMAND_MODE
    return DEFAULT_FORCE_COMMAND_MODE

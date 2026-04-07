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
# Convenience constants extracted from catalog dictionaries
# ---------------------------------------------------------------------------

def _float_bounds(pair: tuple[float, float]) -> tuple[float, float]:
    """Cast a 2-tuple bounds pair to floats."""

    lo, hi = pair
    return float(lo), float(hi)


def _int_bounds(pair: tuple[int, int]) -> tuple[int, int]:
    """Cast a 2-tuple bounds pair to ints."""

    lo, hi = pair
    return int(lo), int(hi)


# Catalog aliases
DEFAULT_CONTROLLER_TYPE = str(CONTROLLER_CATALOG["default_controller_type"])
CONTROLLER_TYPE_ITEMS = tuple(CONTROLLER_CATALOG["controller_type_items"])
CONTROLLER_TYPES = set(CONTROLLER_CATALOG["controller_types"])

DEFAULT_CONTROL_MODE = str(CONTROLLER_CATALOG["default_control_mode"])
DEFAULT_FORCE_COMMAND_MODE = str(CONTROLLER_CATALOG["default_force_command_mode"])
CONTROL_MODE_ITEMS = tuple(CONTROLLER_CATALOG["control_mode_items"])
FORCE_COMMAND_MODE_ITEMS = tuple(CONTROLLER_CATALOG["force_command_mode_items"])
CONTROL_MODES = set(CONTROLLER_CATALOG["control_modes"])
FORCE_COMMAND_MODES = set(CONTROLLER_CATALOG["force_command_modes"])


# Command aliases
DEFAULT_TARGET_FORCE = float(COMMAND_DEFAULTS["target_force"])
DEFAULT_POSITION_TARGET = float(COMMAND_DEFAULTS["position_target"])
DEFAULT_LIFT_TARGET = float(COMMAND_DEFAULTS["lift_target"])
DEFAULT_LIFT_TARGET_MIN, DEFAULT_LIFT_TARGET_MAX = _float_bounds(tuple(COMMAND_BOUNDS["lift_target"]))


# PID aliases
DEFAULT_PID_KP = float(PID_DEFAULTS["kp"])
DEFAULT_PID_KI = float(PID_DEFAULTS["ki"])
DEFAULT_PID_KD = float(PID_DEFAULTS["kd"])
DEFAULT_PID_KP_MIN, DEFAULT_PID_KP_MAX = _float_bounds(tuple(PID_BOUNDS["kp"]))
DEFAULT_PID_KI_MIN, DEFAULT_PID_KI_MAX = _float_bounds(tuple(PID_BOUNDS["ki"]))
DEFAULT_PID_KD_MIN, DEFAULT_PID_KD_MAX = _float_bounds(tuple(PID_BOUNDS["kd"]))


# MPC aliases
DEFAULT_MPC_DT = float(MPC_DEFAULTS["dt"])
DEFAULT_MPC_BLOCK_MASS = float(MPC_DEFAULTS["block_mass"])
DEFAULT_MPC_FRICTION_COEFF = float(MPC_DEFAULTS["friction_coeff"])
DEFAULT_MPC_HORIZON = int(MPC_DEFAULTS["horizon"])
DEFAULT_MPC_SAFETY_MARGIN = float(MPC_DEFAULTS["safety_margin"])
DEFAULT_MPC_Q = float(MPC_DEFAULTS["q"])
DEFAULT_MPC_R = float(MPC_DEFAULTS["r"])
MPC_Q_MIN, MPC_Q_MAX = _float_bounds(tuple(MPC_BOUNDS["q"]))
MPC_R_MIN, MPC_R_MAX = _float_bounds(tuple(MPC_BOUNDS["r"]))
DEFAULT_MPC_LF = float(MPC_DEFAULTS["lf"])
DEFAULT_MPC_LD = float(MPC_DEFAULTS["ld"])
MPC_LF_MIN, MPC_LF_MAX = _float_bounds(tuple(MPC_BOUNDS["lf"]))
MPC_LD_MIN, MPC_LD_MAX = _float_bounds(tuple(MPC_BOUNDS["ld"]))
MPC_HORIZON_MIN, MPC_HORIZON_MAX = _int_bounds(tuple(MPC_BOUNDS["horizon"]))

DEFAULT_OPTIMIZATION_MPC_HORIZON_CAP = int(MPC_DEFAULTS["optimization_horizon_cap"])
OPTIMIZATION_MPC_HORIZON_CAP_MIN, OPTIMIZATION_MPC_HORIZON_CAP_MAX = _int_bounds(tuple(MPC_BOUNDS["optimization_horizon_cap"]))


# Runtime limit aliases
DEFAULT_OUT_LIMIT = float(RUNTIME_CONTROLLER_LIMITS["out_limit"])
DEFAULT_MAX_VEL = float(RUNTIME_CONTROLLER_LIMITS["max_vel"])


# Constructor fallback aliases
DEFAULT_CONTROLLER_OUTPUT_LIMIT = float(CONSTRUCTOR_FALLBACK_LIMITS["controller_output_limit"])
DEFAULT_MPC_RELEASE_FULL_SCALE_FORCE = float(CONSTRUCTOR_FALLBACK_LIMITS["mpc_release_full_scale_force"])


# Force-intent aliases
FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD = float(FORCE_INTENT_DEFAULTS["pre_contact_force_threshold"])
FORCE_INTENT_PRE_CONTACT_FORCE_SCALE = float(FORCE_INTENT_DEFAULTS["pre_contact_force_scale"])
FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE = float(FORCE_INTENT_DEFAULTS["pre_contact_velocity_scale"])
FORCE_INTENT_ZERO_TARGET_TOUCH_THRESHOLD = float(FORCE_INTENT_DEFAULTS["zero_target_touch_threshold"])
FORCE_INTENT_ZERO_TARGET_RELEASE_OPEN_RATIO = float(FORCE_INTENT_DEFAULTS["zero_target_release_open_ratio"])
FORCE_INTENT_RELEASE_TARGET_THRESHOLD = float(FORCE_INTENT_DEFAULTS["release_target_threshold"])
FORCE_INTENT_RELEASE_CONTACT_THRESHOLD = float(FORCE_INTENT_DEFAULTS["release_contact_threshold"])
FORCE_INTENT_RELEASE_CONTACT_HYSTERESIS = float(FORCE_INTENT_DEFAULTS["release_contact_hysteresis"])
FORCE_INTENT_RELEASE_CONTACT_CONFIRM_STEPS = int(FORCE_INTENT_DEFAULTS["release_contact_confirm_steps"])
FORCE_INTENT_RELEASE_NOISE_FORCE_FLOOR = float(FORCE_INTENT_DEFAULTS["release_noise_force_floor"])
FORCE_INTENT_RELEASE_CONTACT_FILTER_ALPHA = float(FORCE_INTENT_DEFAULTS["release_contact_filter_alpha"])
FORCE_INTENT_RELEASE_CONTACT_VELOCITY_SCALE = float(FORCE_INTENT_DEFAULTS["release_contact_velocity_scale"])
FORCE_INTENT_RELEASE_HOLD_NONNEGATIVE = bool(FORCE_INTENT_DEFAULTS["release_hold_nonnegative"])
FORCE_INTENT_RELEASE_FULL_SCALE_FORCE = float(FORCE_INTENT_DEFAULTS["release_full_scale_force"])
FORCE_INTENT_RELEASE_BASE_OPEN = float(FORCE_INTENT_DEFAULTS["release_base_open"])
FORCE_INTENT_RELEASE_EXTRA_OPEN = float(FORCE_INTENT_DEFAULTS["release_extra_open"])
FORCE_INTENT_RELEASE_CURVE_GAIN = float(FORCE_INTENT_DEFAULTS["release_curve_gain"])
FORCE_INTENT_LOW_FORCE_TARGET_THRESHOLD = float(FORCE_INTENT_DEFAULTS["low_force_target_threshold"])
FORCE_INTENT_LOW_FORCE_PRECONTACT_OUTPUT_RATIO = float(FORCE_INTENT_DEFAULTS["low_force_precontact_output_ratio"])
FORCE_INTENT_LOW_FORCE_VELOCITY_SCALE = float(FORCE_INTENT_DEFAULTS["low_force_velocity_scale"])
FORCE_INTENT_OBSERVER_WINDUP_TARGET_THRESHOLD = float(FORCE_INTENT_DEFAULTS["observer_windup_target_threshold"])
FORCE_INTENT_OBSERVER_WINDUP_FORCE_THRESHOLD = float(FORCE_INTENT_DEFAULTS["observer_windup_force_threshold"])
FORCE_INTENT_OPEN_LOOP_FORCE_TOLERANCE = float(FORCE_INTENT_DEFAULTS["open_loop_force_tolerance"])


# MPC observer aliases
DEFAULT_MPC_K0 = float(MPC_OBSERVER_DEFAULTS["k0"])
DEFAULT_MPC_K1 = float(MPC_OBSERVER_DEFAULTS["k1"])
DEFAULT_MPC_OBSERVER_DISTURBANCE_LIMIT = float(MPC_OBSERVER_DEFAULTS["disturbance_limit"])
DEFAULT_MPC_SOFT_CONTACT_FORCE_RISE_THRESHOLD = float(MPC_OBSERVER_DEFAULTS["soft_contact_force_rise_threshold"])
DEFAULT_MPC_SOFT_CONTACT_LF = float(MPC_OBSERVER_DEFAULTS["soft_contact_lf"])
DEFAULT_MPC_SOFT_CONTACT_LD = float(MPC_OBSERVER_DEFAULTS["soft_contact_ld"])
DEFAULT_MPC_SOFT_CONTACT_PRECONTACT_VEL_SCALE = float(MPC_OBSERVER_DEFAULTS["soft_contact_precontact_vel_scale"])


# Common aggregate aliases
DEFAULT_LIFT_BOUNDS = tuple(COMMAND_BOUNDS["lift_target"])
DEFAULT_PID_GAIN_BOUNDS = {
    "kp": tuple(PID_BOUNDS["kp"]),
    "ki": tuple(PID_BOUNDS["ki"]),
    "kd": tuple(PID_BOUNDS["kd"]),
}

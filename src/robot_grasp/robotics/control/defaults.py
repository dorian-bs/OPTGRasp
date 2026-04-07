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
# Programmatic constant derivation from canonical section dicts
# ---------------------------------------------------------------------------


def _derive_constants(
    prefix: str,
    section_dict: dict,
    *,
    overrides: dict[str, str] | None = None,
) -> dict[str, object]:
    """Generate module-level constant names from a defaults section dict.

    For each *key* in *section_dict*, produce ``{PREFIX}_{KEY}`` (upper-cased).
    *overrides* lets callers map irregular keys to explicit constant names.
    Mutable container values (sets, dicts) are defensively copied.
    """
    out: dict[str, object] = {}
    _overrides = overrides or {}
    for key, value in section_dict.items():
        if key in _overrides:
            const_name = _overrides[key]
        elif prefix:
            const_name = f"{prefix}_{key}".upper()
        else:
            const_name = key.upper()
        # Defensive copy for mutable container types
        if isinstance(value, set):
            value = set(value)
        elif isinstance(value, dict):
            from copy import copy
            value = copy(value)
        out[const_name] = value
    return out


def _derive_bounds_constants(
    prefix: str,
    bounds_dict: dict,
    *,
    overrides: dict[str, tuple[str, str]] | None = None,
) -> dict[str, object]:
    """Generate ``_MIN`` / ``_MAX`` constant pairs from a bounds dict.

    Each value in *bounds_dict* must be a ``(lo, hi)`` pair.  The generated
    names follow ``{PREFIX}_{KEY}_MIN`` / ``{PREFIX}_{KEY}_MAX`` unless an
    *override* provides explicit ``(min_name, max_name)``.
    """
    out: dict[str, object] = {}
    _overrides = overrides or {}
    for key, pair in bounds_dict.items():
        lo, hi = pair
        if key in _overrides:
            min_name, max_name = _overrides[key]
        elif prefix:
            base = f"{prefix}_{key}".upper()
            min_name = f"{base}_MIN"
            max_name = f"{base}_MAX"
        else:
            base = key.upper()
            min_name = f"{base}_MIN"
            max_name = f"{base}_MAX"
        out[min_name] = type(lo)(lo)
        out[max_name] = type(hi)(hi)
    return out


# --- build the full generated-constant dict --------------------------------

_GENERATED: dict[str, object] = {}

# Catalog — no prefix, keys already carry their own naming convention
_GENERATED.update(_derive_constants("", CONTROLLER_CATALOG))

# Command defaults and bounds
_GENERATED.update(_derive_constants("DEFAULT", COMMAND_DEFAULTS))
_GENERATED.update(_derive_bounds_constants("DEFAULT", COMMAND_BOUNDS))

# PID defaults and bounds
_GENERATED.update(_derive_constants("DEFAULT_PID", PID_DEFAULTS))
_GENERATED.update(_derive_bounds_constants("DEFAULT_PID", PID_BOUNDS))

# MPC defaults and bounds
_GENERATED.update(_derive_constants("DEFAULT_MPC", MPC_DEFAULTS, overrides={
    "optimization_horizon_cap": "DEFAULT_OPTIMIZATION_MPC_HORIZON_CAP",
}))
_GENERATED.update(_derive_bounds_constants("MPC", MPC_BOUNDS, overrides={
    "optimization_horizon_cap": (
        "OPTIMIZATION_MPC_HORIZON_CAP_MIN",
        "OPTIMIZATION_MPC_HORIZON_CAP_MAX",
    ),
}))

# Runtime limit aliases
_GENERATED.update(_derive_constants("DEFAULT", RUNTIME_CONTROLLER_LIMITS))

# Constructor fallback aliases
_GENERATED.update(_derive_constants("DEFAULT", CONSTRUCTOR_FALLBACK_LIMITS))

# Force-intent aliases
_GENERATED.update(_derive_constants("FORCE_INTENT", FORCE_INTENT_DEFAULTS))

# MPC observer aliases
_GENERATED.update(_derive_constants("DEFAULT_MPC", MPC_OBSERVER_DEFAULTS, overrides={
    "disturbance_limit": "DEFAULT_MPC_OBSERVER_DISTURBANCE_LIMIT",
}))

globals().update(_GENERATED)


# ---------------------------------------------------------------------------
# Compile-time check: critical constant names must survive generation
# ---------------------------------------------------------------------------

_CRITICAL_NAMES = (
    "DEFAULT_CONTROLLER_TYPE",
    "DEFAULT_TARGET_FORCE",
    "DEFAULT_PID_KP",
    "DEFAULT_MPC_HORIZON",
    "DEFAULT_MPC_Q",
    "FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD",
    "FORCE_INTENT_RELEASE_FULL_SCALE_FORCE",
    "DEFAULT_MPC_K0",
    "DEFAULT_OUT_LIMIT",
    "DEFAULT_CONTROLLER_OUTPUT_LIMIT",
    "DEFAULT_OPTIMIZATION_MPC_HORIZON_CAP",
    "MPC_HORIZON_MIN",
    "DEFAULT_PID_KP_MIN",
)
for _name in _CRITICAL_NAMES:
    assert _name in _GENERATED, f"Critical constant {_name!r} was not generated"


# Common aggregate aliases (composites that are not auto-derivable)
DEFAULT_LIFT_BOUNDS = tuple(COMMAND_BOUNDS["lift_target"])
DEFAULT_PID_GAIN_BOUNDS = {
    "kp": tuple(PID_BOUNDS["kp"]),
    "ki": tuple(PID_BOUNDS["ki"]),
    "kd": tuple(PID_BOUNDS["kd"]),
}


# ---------------------------------------------------------------------------
# Bulk-apply helper for force-intent defaults
# ---------------------------------------------------------------------------


def _apply_force_intent_defaults(controller_instance: object) -> None:
    """Copy all FORCE_INTENT_DEFAULTS into *controller_instance* as attributes.

    Each dict key becomes an instance attribute with the same name, e.g.
    ``FORCE_INTENT_DEFAULTS["pre_contact_force_threshold"]`` is written to
    ``controller_instance.pre_contact_force_threshold``.
    """
    for key, value in FORCE_INTENT_DEFAULTS.items():
        setattr(controller_instance, key, value)

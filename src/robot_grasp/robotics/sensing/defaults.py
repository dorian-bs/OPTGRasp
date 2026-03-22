"""Centralized sensing defaults and model-family constants."""

from pathlib import Path
from copy import deepcopy
import math

# Canonical model names and available options
DEFAULT_SENSOR_MODEL = "ideal"
DEFAULT_TACTILE_SENSOR_MODEL = "N1"
SENSOR_MODEL_OPTIONS = ("ideal", "P1", "N1", "A2")

PASSIVE_SENSOR_FAMILIES = {"P1"}
ANALYTICAL_SENSOR_FAMILIES = {"N1"}
SURROGATE_SENSOR_FAMILIES = {"A2"}
MODELED_SENSOR_FAMILIES = (
    PASSIVE_SENSOR_FAMILIES
    | ANALYTICAL_SENSOR_FAMILIES
    | SURROGATE_SENSOR_FAMILIES
)
# Families accepted by tip XML injection (includes IDEAL explicitly).
INJECTABLE_TIP_SENSOR_FAMILIES = MODELED_SENSOR_FAMILIES | {"IDEAL"}
_PROCESSOR_BY_IMPLEMENTED_MODEL = {
    "P1": "passive",
    "N1": "analytical",
    "A2": "surrogate",
}

# Generic sensor runtime defaults
DEFAULT_SENSOR_CHANNEL = 0
DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED = True
DEFAULT_SENSOR_SYNC_ALL_TIPS = True

# Tip morphology backend defaults
TIP_BODY_TYPE_FLEXCOMP = "flexcomp"
TIP_BODY_TYPE_BASIC_SOFT = "basic_soft"
TIP_BODY_TYPE_OPTIONS = (
    TIP_BODY_TYPE_FLEXCOMP,
    TIP_BODY_TYPE_BASIC_SOFT,
)
DEFAULT_TIP_BODY_TYPE = TIP_BODY_TYPE_FLEXCOMP

# Tip contact-profile defaults (MuJoCo geom/flex contact tuning)
TIP_CONTACT_PROFILE_BALANCED = "balanced"
TIP_CONTACT_PROFILE_SOFT_BIOMIMETIC = "soft_biomimetic"
TIP_CONTACT_PROFILE_FORCE_TRACKING = "force_tracking"
TIP_CONTACT_PROFILE_HUMAN_TOUCH = "human_touch"

TIP_CONTACT_PROFILE_OPTIONS = (
    TIP_CONTACT_PROFILE_BALANCED,
    TIP_CONTACT_PROFILE_SOFT_BIOMIMETIC,
    TIP_CONTACT_PROFILE_FORCE_TRACKING,
    TIP_CONTACT_PROFILE_HUMAN_TOUCH,
)
DEFAULT_TIP_CONTACT_PROFILE = TIP_CONTACT_PROFILE_BALANCED

TIP_CONTACT_PROFILE_PARAMS = {
    TIP_CONTACT_PROFILE_BALANCED: {
        "solref": "0.016 0.9",
        "solimp": "0.88 0.96 0.002 0.5 2",
        "friction": "1.35 0.2 0.0003",
        "conaffinity": "1",
    },
    TIP_CONTACT_PROFILE_SOFT_BIOMIMETIC: {
        "solref": "0.032 0.75",
        "solimp": "0.78 0.92 0.004 0.65 2",
        "friction": "1.05 0.08 0.00015",
        "conaffinity": "1",
    },
    TIP_CONTACT_PROFILE_FORCE_TRACKING: {
        "solref": "0.011 1.05",
        "solimp": "0.93 0.985 0.001 0.4 2",
        "friction": "1.6 0.28 0.00045",
        "conaffinity": "1",
    },
    TIP_CONTACT_PROFILE_HUMAN_TOUCH: {
        "solref": "0.024 0.82",
        "solimp": "0.84 0.94 0.003 0.58 2",
        "friction": "1.9 0.35 0.0006",
        "conaffinity": "1",
    },
}

TIP_CONTACT_PROFILE_BY_FAMILY = {
    "IDEAL": TIP_CONTACT_PROFILE_BALANCED,
    "P1": TIP_CONTACT_PROFILE_BALANCED,
    "N1": TIP_CONTACT_PROFILE_FORCE_TRACKING,
    "A2": TIP_CONTACT_PROFILE_SOFT_BIOMIMETIC,
}

# Tip material-profile defaults (flex elasticity tuning)
TIP_MATERIAL_PROFILE_BALANCED = "balanced"
TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL = "passive_structural"
TIP_MATERIAL_PROFILE_FORCE_TRACKING = "force_tracking"
TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC = "soft_biomimetic"
TIP_MATERIAL_PROFILE_HUMAN_TOUCH = "human_touch"

TIP_MATERIAL_PROFILE_OPTIONS = (
    TIP_MATERIAL_PROFILE_BALANCED,
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH,
)
DEFAULT_TIP_MATERIAL_PROFILE = TIP_MATERIAL_PROFILE_BALANCED

TIP_MATERIAL_PROFILE_PARAMS = {
    TIP_MATERIAL_PROFILE_BALANCED: {
        "young": "2.4e4",
        "damping": "0.06",
    },
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL: {
        "young": "3.2e4",
        "damping": "0.07",
    },
    TIP_MATERIAL_PROFILE_FORCE_TRACKING: {
        "young": "5e4",
        "damping": "0.08",
    },
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC: {
        "young": "1e4",
        "damping": "0.09",
    },
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH: {
        "young": "7.5e3",
        "damping": "0.1",
    },
}

TIP_MATERIAL_PROFILE_BY_FAMILY = {
    "IDEAL": TIP_MATERIAL_PROFILE_BALANCED,
    "P1": TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    "N1": TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    "A2": TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
}

_MATERIAL_PROFILE_FROM_CONTACT_PROFILE = {
    TIP_CONTACT_PROFILE_BALANCED: TIP_MATERIAL_PROFILE_BALANCED,
    TIP_CONTACT_PROFILE_SOFT_BIOMIMETIC: TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
    TIP_CONTACT_PROFILE_FORCE_TRACKING: TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    TIP_CONTACT_PROFILE_HUMAN_TOUCH: TIP_MATERIAL_PROFILE_HUMAN_TOUCH,
}

DEFAULT_SENSOR_SIGN_MODE = "normalized"
DEFAULT_SENSOR_SIGN_MODE_FALLBACK = "raw"
SENSOR_SIGN_MODE_ITEMS = ("raw", "normalized")
SENSOR_SIGN_MODES = {"raw", "normalized"}

# Baseline context defaults
DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C = 25.0
DEFAULT_SENSOR_CONTEXT_HUMAN_TOUCH = False
DEFAULT_SENSOR_CONTEXT_COMPRESSION_DEPTH_M = 0.0

BENCHMARK_MODE_IDEAL = "ideal"
BENCHMARK_MODE_PASSIVE = "passive"
BENCHMARK_MODE_ANALYTICAL = "analytical"
BENCHMARK_MODE_SURROGATE = "surrogate"

# Analytical (N1) defaults
DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M = 3000.0
DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V = 0.0
DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M = 3000.0
DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2 = 0.0
DEFAULT_ANALYTICAL_MIN_VOLTAGE_V = 0.0
DEFAULT_ANALYTICAL_MAX_VOLTAGE_V = None
DEFAULT_ANALYTICAL_FORCE_DEADZONE_N = 0.02
DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO = 1.05
DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND = 0.9
DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S = 0.02

# Surrogate (A2) defaults
DEFAULT_SURROGATE_ARTIFACT_REL_PATH = "data/sensor_models/surrogate/A2_surrogate.npz"
DEFAULT_SURROGATE_OUTPUT_DIM = 32
DEFAULT_SURROGATE_INPUT_SCALE_XY_M = 0.01
DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M = 0.004
DEFAULT_SURROGATE_OUTPUT_SCALE = 1.0
DEFAULT_SURROGATE_SCALAR_MODE = "l2"
DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N = 3e-4

# Default tip parameter presets used by `presets.py`
DEFAULT_TIP_LENGTH_M = 0.06
DEFAULT_TIP_DIAMETER_M = 0.025
DEFAULT_TIP_CENTER_RATIO = 1.0
DEFAULT_TOUCH_SITE_RATIO = 1.0
DEFAULT_FLEX_BASE_LENGTH_RATIO = 0.5
DEFAULT_FLEX_TOUCH_OFFSET_M = 0.02
DEFAULT_CAVITY_POS_RATIO = 0.075
DEFAULT_RING_Z_RATIO = 1.0
DEFAULT_TIP_SITE_RADIUS_RATIO = 2
DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO = 0.128
DEFAULT_A2_SURFACE_X_RADIUS_RATIO = 0.32
DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO = 0.104
DEFAULT_TIP_DISTAL_LINK_MASS = "0.018"
DEFAULT_TIP_SOFT_MASS = "0.012"
DEFAULT_TIP_SHAPE = "mesh"
DEFAULT_TIP_DOF = "trilinear"
DEFAULT_TIP_DIM = "3"
DEFAULT_TIP_MESH_SCALE = "0.01 0.01 0.01"
DEFAULT_TIP_ORIGIN = "0 0 1.875"
DEFAULT_TIP_COUNT = "6 6 12"
DEFAULT_TIP_SPACING = "0.005 0.005 0.0035"
DEFAULT_TIP_FLEX_RADIUS = "0.00"

DEFAULT_P1_TIP_YOUNG = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL]["young"]
DEFAULT_P1_TIP_DAMPING = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL]["damping"]
DEFAULT_N1_TIP_YOUNG = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_FORCE_TRACKING]["young"]
DEFAULT_N1_TIP_DAMPING = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_FORCE_TRACKING]["damping"]
DEFAULT_A2_TIP_YOUNG = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC]["young"]
DEFAULT_A2_TIP_DAMPING = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC]["damping"]

# Grouped sections for discoverable defaults access.
SENSOR_MODEL_DEFAULTS = {
    "default_sensor_model": DEFAULT_SENSOR_MODEL,
    "default_tactile_sensor_model": DEFAULT_TACTILE_SENSOR_MODEL,
    "sensor_model_options": SENSOR_MODEL_OPTIONS,
    "default_sensor_channel": DEFAULT_SENSOR_CHANNEL,
    "default_sensor_saturation_limits_enabled": DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED,
    "default_sensor_sync_all_tips": DEFAULT_SENSOR_SYNC_ALL_TIPS,
    "default_sensor_sign_mode": DEFAULT_SENSOR_SIGN_MODE,
    "default_sensor_sign_mode_fallback": DEFAULT_SENSOR_SIGN_MODE_FALLBACK,
    "sensor_sign_mode_items": SENSOR_SIGN_MODE_ITEMS,
}

TIP_BACKEND_DEFAULTS = {
    "default_tip_body_type": DEFAULT_TIP_BODY_TYPE,
    "tip_body_type_options": TIP_BODY_TYPE_OPTIONS,
    "default_tip_contact_profile": DEFAULT_TIP_CONTACT_PROFILE,
    "tip_contact_profile_options": TIP_CONTACT_PROFILE_OPTIONS,
    "default_tip_material_profile": DEFAULT_TIP_MATERIAL_PROFILE,
    "tip_material_profile_options": TIP_MATERIAL_PROFILE_OPTIONS,
}

TIP_GEOMETRY_DEFAULTS = {
    "tip_length_m": DEFAULT_TIP_LENGTH_M,
    "tip_diameter_m": DEFAULT_TIP_DIAMETER_M,
    "tip_center_ratio": DEFAULT_TIP_CENTER_RATIO,
    "touch_site_ratio": DEFAULT_TOUCH_SITE_RATIO,
    "flex_base_length_ratio": DEFAULT_FLEX_BASE_LENGTH_RATIO,
    "flex_touch_offset_m": DEFAULT_FLEX_TOUCH_OFFSET_M,
    "cavity_pos_ratio": DEFAULT_CAVITY_POS_RATIO,
    "ring_z_ratio": DEFAULT_RING_Z_RATIO,
    "tip_site_radius_ratio": DEFAULT_TIP_SITE_RADIUS_RATIO,
    "n1_cavity_site_radius_ratio": DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO,
    "a2_surface_x_radius_ratio": DEFAULT_A2_SURFACE_X_RADIUS_RATIO,
    "a2_surface_site_radius_ratio": DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO,
    "tip_distal_link_mass": DEFAULT_TIP_DISTAL_LINK_MASS,
    "tip_soft_mass": DEFAULT_TIP_SOFT_MASS,
    "tip_shape": DEFAULT_TIP_SHAPE,
    "tip_dof": DEFAULT_TIP_DOF,
    "tip_dim": DEFAULT_TIP_DIM,
    "tip_mesh_scale": DEFAULT_TIP_MESH_SCALE,
    "tip_origin": DEFAULT_TIP_ORIGIN,
    "tip_count": DEFAULT_TIP_COUNT,
    "tip_spacing": DEFAULT_TIP_SPACING,
    "tip_flex_radius": DEFAULT_TIP_FLEX_RADIUS,
}

ANALYTICAL_SENSOR_DEFAULTS = {
    "stiffness_n_per_m": DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
    "voltage_bias_v": DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V,
    "voltage_gain_v_per_m": DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M,
    "voltage_quadratic_v_per_m2": DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2,
    "min_voltage_v": DEFAULT_ANALYTICAL_MIN_VOLTAGE_V,
    "max_voltage_v": DEFAULT_ANALYTICAL_MAX_VOLTAGE_V,
    "force_deadzone_n": DEFAULT_ANALYTICAL_FORCE_DEADZONE_N,
    "depth_force_consistency_ratio": DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO,
    "depth_force_blend": DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND,
    "depth_dynamics_tau_s": DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S,
}

SURROGATE_SENSOR_DEFAULTS = {
    "artifact_rel_path": DEFAULT_SURROGATE_ARTIFACT_REL_PATH,
    "output_dim": DEFAULT_SURROGATE_OUTPUT_DIM,
    "input_scale_xy_m": DEFAULT_SURROGATE_INPUT_SCALE_XY_M,
    "input_scale_depth_m": DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M,
    "output_scale": DEFAULT_SURROGATE_OUTPUT_SCALE,
    "scalar_mode": DEFAULT_SURROGATE_SCALAR_MODE,
    "force_to_depth_m_per_n": DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N,
}

SENSOR_CONTEXT_DEFAULTS = {
    "temperature_c": DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C,
    "human_touch": DEFAULT_SENSOR_CONTEXT_HUMAN_TOUCH,
    "compression_depth_m": DEFAULT_SENSOR_CONTEXT_COMPRESSION_DEPTH_M,
}


def export_defaults() -> dict[str, object]:
    """Return a deep-copied snapshot of grouped sensing defaults."""

    return {
        "sensor_model": deepcopy(SENSOR_MODEL_DEFAULTS),
        "tip_backend": deepcopy(TIP_BACKEND_DEFAULTS),
        "tip_geometry": deepcopy(TIP_GEOMETRY_DEFAULTS),
        "tip_contact_profiles": deepcopy(TIP_CONTACT_PROFILE_PARAMS),
        "tip_material_profiles": deepcopy(TIP_MATERIAL_PROFILE_PARAMS),
        "tip_contact_profile_by_family": deepcopy(TIP_CONTACT_PROFILE_BY_FAMILY),
        "tip_material_profile_by_family": deepcopy(TIP_MATERIAL_PROFILE_BY_FAMILY),
        "analytical": deepcopy(ANALYTICAL_SENSOR_DEFAULTS),
        "surrogate": deepcopy(SURROGATE_SENSOR_DEFAULTS),
        "context": deepcopy(SENSOR_CONTEXT_DEFAULTS),
    }


def default_tip_profiles_for_family(family_name: str) -> dict[str, str]:
    """Return both default contact and material profiles for a family."""

    return {
        "contact": default_tip_contact_profile_for_family(family_name),
        "material": default_tip_material_profile_for_family(family_name),
    }


def sensor_model_stem(model_name: str) -> str:
    """Return normalized model stem without path/extension or sensor_ prefix."""

    stem = Path(str(model_name or "").strip()).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_") :]
    return stem


def infer_sensor_family(model_name: str) -> str:
    """Infer model family token (IDEAL/P1/N1/A2/...) from a model string."""

    stem = sensor_model_stem(model_name)
    if not stem:
        return ""
    if stem.lower() == DEFAULT_SENSOR_MODEL:
        return "IDEAL"
    return stem.split("_", 1)[0].upper()


def canonical_tip_contact_profile(profile_name) -> str:
    """Canonicalize user-facing contact profile aliases."""

    raw = str(profile_name or "").strip().lower()
    if not raw:
        return DEFAULT_TIP_CONTACT_PROFILE

    if raw in {"default", "benchmark", "balanced"}:
        return TIP_CONTACT_PROFILE_BALANCED

    if raw in {
        "soft",
        "soft_biomimetic",
        "soft-biomimetic",
        "compliant",
        "gel",
        "a2",
    }:
        return TIP_CONTACT_PROFILE_SOFT_BIOMIMETIC

    if raw in {
        "force",
        "force_tracking",
        "force-tracking",
        "precision",
        "rigid",
        "n1",
    }:
        return TIP_CONTACT_PROFILE_FORCE_TRACKING

    if raw in {"human", "human_touch", "human-touch", "interactive"}:
        return TIP_CONTACT_PROFILE_HUMAN_TOUCH

    return DEFAULT_TIP_CONTACT_PROFILE


def tip_contact_profile_params(profile_name) -> dict[str, str]:
    """Return a copy of the contact parameter block for a profile name."""

    canonical = canonical_tip_contact_profile(profile_name)
    return dict(TIP_CONTACT_PROFILE_PARAMS.get(canonical, TIP_CONTACT_PROFILE_PARAMS[DEFAULT_TIP_CONTACT_PROFILE]))


def default_tip_contact_profile_for_family(family_name: str) -> str:
    """Resolve default contact profile by implemented sensor family."""

    family = infer_sensor_family(str(family_name or ""))
    if not family:
        family = "IDEAL"
    return str(TIP_CONTACT_PROFILE_BY_FAMILY.get(family, DEFAULT_TIP_CONTACT_PROFILE))


def canonical_tip_material_profile(profile_name) -> str:
    """Canonicalize user-facing material profile aliases."""

    raw = str(profile_name or "").strip().lower()
    if not raw:
        return DEFAULT_TIP_MATERIAL_PROFILE

    if raw in {"default", "benchmark", "balanced", "ideal"}:
        return TIP_MATERIAL_PROFILE_BALANCED

    if raw in {
        "passive",
        "passive_structural",
        "passive-structural",
        "p1",
    }:
        return TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL

    if raw in {
        "force",
        "force_tracking",
        "force-tracking",
        "precision",
        "n1",
    }:
        return TIP_MATERIAL_PROFILE_FORCE_TRACKING

    if raw in {
        "soft",
        "soft_biomimetic",
        "soft-biomimetic",
        "gel",
        "a2",
    }:
        return TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC

    if raw in {"human", "human_touch", "human-touch", "interactive"}:
        return TIP_MATERIAL_PROFILE_HUMAN_TOUCH

    return DEFAULT_TIP_MATERIAL_PROFILE


def tip_material_profile_params(profile_name) -> dict[str, str]:
    """Return a copy of the material parameter block for a profile name."""

    canonical = canonical_tip_material_profile(profile_name)
    return dict(TIP_MATERIAL_PROFILE_PARAMS.get(canonical, TIP_MATERIAL_PROFILE_PARAMS[DEFAULT_TIP_MATERIAL_PROFILE]))


def default_tip_material_profile_for_family(family_name: str) -> str:
    """Resolve default material profile by implemented sensor family."""

    family = infer_sensor_family(str(family_name or ""))
    if not family:
        family = "IDEAL"
    return str(TIP_MATERIAL_PROFILE_BY_FAMILY.get(family, DEFAULT_TIP_MATERIAL_PROFILE))


def tip_material_profile_from_contact_profile(profile_name) -> str:
    """Map contact-profile aliases onto the closest material-profile name."""

    canonical_contact = canonical_tip_contact_profile(profile_name)
    return str(_MATERIAL_PROFILE_FROM_CONTACT_PROFILE.get(canonical_contact, DEFAULT_TIP_MATERIAL_PROFILE))


def solref_solimp_from_material(
    *,
    young: float,
    damping: float,
    poisson: float,
) -> tuple[str, str]:
    """Approximate MuJoCo contact impedance from material-space controls.

    The mapping is monotonic in stiffness and damping so UI slider changes are
    predictable across both flexcomp and basic-soft tip backends.
    """

    try:
        y = float(young)
    except (TypeError, ValueError):
        y = 2.4e4
    try:
        d = float(damping)
    except (TypeError, ValueError):
        d = 0.06
    try:
        p = float(poisson)
    except (TypeError, ValueError):
        p = 0.35

    y = min(max(y, 1e3), 2e5)
    d = min(max(d, 0.0), 0.35)
    p = min(max(p, 0.0), 0.49)

    stiffness_norm = (math.log10(y) - 3.0) / (math.log10(2e5) - 3.0)
    stiffness_norm = min(max(stiffness_norm, 0.0), 1.0)
    damping_norm = d / 0.35
    poisson_norm = p / 0.49

    solref_time = 0.040 - 0.028 * stiffness_norm + 0.006 * damping_norm
    solref_time = min(max(solref_time, 0.006), 0.055)
    solref_dampratio = 0.62 + 0.55 * stiffness_norm + 0.20 * damping_norm + 0.12 * poisson_norm
    solref_dampratio = min(max(solref_dampratio, 0.5), 1.4)

    solimp_a = 0.76 + 0.20 * stiffness_norm
    solimp_b = 0.90 + 0.09 * stiffness_norm
    solimp_c = 0.0045 - 0.0033 * stiffness_norm + 0.0014 * damping_norm
    solimp_c = min(max(solimp_c, 0.0005), 0.01)
    solimp_d = 0.72 - 0.32 * stiffness_norm + 0.10 * (1.0 - poisson_norm)
    solimp_d = min(max(solimp_d, 0.2), 0.95)

    solref = f"{solref_time:.6f} {solref_dampratio:.6f}".rstrip("0").rstrip(".")
    if " " not in solref:
        solref = f"{solref_time:.6f}".rstrip("0").rstrip(".") + " " + f"{solref_dampratio:.6f}".rstrip("0").rstrip(".")

    a = f"{solimp_a:.6f}".rstrip("0").rstrip(".")
    b = f"{solimp_b:.6f}".rstrip("0").rstrip(".")
    c = f"{solimp_c:.6f}".rstrip("0").rstrip(".")
    d_out = f"{solimp_d:.6f}".rstrip("0").rstrip(".")
    solimp = f"{a} {b} {c} {d_out} 2"
    return solref, solimp


def canonical_sensor_model_name(model_name: str) -> str:
    """Canonicalize known family names while preserving unknown variants."""

    stem = sensor_model_stem(model_name)
    if not stem:
        return DEFAULT_SENSOR_MODEL
    if stem.lower() == DEFAULT_SENSOR_MODEL:
        return DEFAULT_SENSOR_MODEL

    upper = str(stem).upper()
    if upper in MODELED_SENSOR_FAMILIES:
        return upper
    return str(stem)


def default_processor_for_model(model_name: str) -> str:
    """Resolve the default processor name for a sensor model string."""

    canonical = canonical_sensor_model_name(model_name)
    if canonical == DEFAULT_SENSOR_MODEL:
        return DEFAULT_SENSOR_MODEL
    if canonical in _PROCESSOR_BY_IMPLEMENTED_MODEL:
        return _PROCESSOR_BY_IMPLEMENTED_MODEL[canonical]
    return "auto"


def canonical_tip_body_type(body_type) -> str:
    """Canonicalize tip-body backend name while accepting common aliases."""

    raw = str(body_type or "").strip().lower()
    if not raw:
        return DEFAULT_TIP_BODY_TYPE

    if raw in {"flex", "flexcomp", "flex_comp", "deformable", "true_soft"}:
        return TIP_BODY_TYPE_FLEXCOMP

    if raw in {
        "basic",
        "basic_soft",
        "basic-soft",
        "soft_basic",
        "primitive",
        "geom",
        "geoms",
    }:
        return TIP_BODY_TYPE_BASIC_SOFT

    return DEFAULT_TIP_BODY_TYPE

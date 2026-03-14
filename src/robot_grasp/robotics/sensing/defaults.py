"""Centralized sensing defaults and model-family constants."""

from pathlib import Path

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
DEFAULT_FLEX_TOUCH_OFFSET_M = 0.026
DEFAULT_CAVITY_POS_RATIO = 0.075
DEFAULT_RING_Z_RATIO = 1.0
DEFAULT_TIP_SITE_RADIUS_RATIO = 1.02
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

DEFAULT_P1_TIP_YOUNG = "3.2e4"
DEFAULT_P1_TIP_DAMPING = "0.07"
DEFAULT_N1_TIP_YOUNG = "2.0e4"
DEFAULT_N1_TIP_DAMPING = "0.06"
DEFAULT_A2_TIP_YOUNG = "8.5e3"
DEFAULT_A2_TIP_DAMPING = "0.09"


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

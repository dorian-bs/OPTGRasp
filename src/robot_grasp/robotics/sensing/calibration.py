"""Contact impedance calibration and material-to-MuJoCo conversion.

Role in runtime architecture:
    Converts material properties (Young's modulus, damping, Poisson ratio) into
    MuJoCo-compatible contact impedance parameters (solref/solimp) via
    geometry- and timestep-aware piecewise-linear calibration curves.
Key collaborators:
    - ``robot_grasp.robotics.sensing.constants`` (calibration curves, ranges, geometry)
    - ``robot_grasp.robotics.sensing.defaults`` (re-exports everything)
Invariants and safety constraints:
    - Calibration outputs must remain within physically motivated MuJoCo bounds.
    - The mapping must stay geometry- and timestep-aware so identical material
      tuples do not yield unrealistically similar contact across scales.
"""

import functools
import math
from copy import deepcopy
from typing import Mapping, Sequence

from .constants import (
    CONTACT_IMPEDANCE_CALIBRATION_CURVES,
    CONTACT_IMPEDANCE_CALIBRATION_RANGE,
    DEFAULT_CONTACT_CALIBRATION_EFFECTIVE_MASS_KG,
    DEFAULT_CONTACT_CALIBRATION_INDENTATION_RATIO,
    DEFAULT_CONTACT_CALIBRATION_TIMESTEP_S,
    DEFAULT_SENSOR_MODEL,
    DEFAULT_TIP_BODY_TYPE,
    DEFAULT_TIP_DIAMETER_M,
    DEFAULT_TIP_MATERIAL_PROFILE,
    DEFAULTS_SECTIONS,
    MODELED_SENSOR_FAMILIES,
    TIP_MATERIAL_PROFILE_BY_FAMILY,
    TIP_MATERIAL_PROFILE_PARAMS,
    _PROCESSOR_BY_IMPLEMENTED_MODEL,
    _TIP_BODY_ALIASES,
    _TIP_MATERIAL_PROFILE_ALIASES,
)


def _piecewise_linear(points: Sequence[tuple[float, float]], x: float) -> float:
    """Evaluate a piecewise-linear calibration curve at *x*."""
    if not points:
        raise ValueError("Calibration curve cannot be empty")
    if len(points) == 1:
        return float(points[0][1])

    x_val = float(x)
    sorted_points = sorted((float(px), float(py)) for px, py in points)
    if x_val <= sorted_points[0][0]:
        return float(sorted_points[0][1])
    if x_val >= sorted_points[-1][0]:
        return float(sorted_points[-1][1])

    for (x0, y0), (x1, y1) in zip(sorted_points, sorted_points[1:]):
        if x0 <= x_val <= x1:
            if x1 == x0:
                return float(y1)
            alpha = (x_val - x0) / (x1 - x0)
            return float(y0 + alpha * (y1 - y0))
    return float(sorted_points[-1][1])


def _calibration_curve_points(
    calibration_curves: Mapping[str, Sequence[tuple[float, float]]] | None,
    key: str,
) -> Sequence[tuple[float, float]]:
    """Resolve calibration curve points, falling back to built-in curves."""
    if calibration_curves and key in calibration_curves:
        candidate = calibration_curves[key]
        if candidate:
            return candidate
    return CONTACT_IMPEDANCE_CALIBRATION_CURVES[key]


def export_defaults() -> dict[str, object]:
    """Return a deep-copied snapshot of grouped sensing defaults."""

    return {name: deepcopy(values) for name, values in DEFAULTS_SECTIONS.items()}


@functools.lru_cache(maxsize=64)
def sensor_model_stem(model_name: str) -> str:
    """Return normalized model stem without path/extension or sensor_ prefix."""

    raw = str(model_name or "").strip()
    # Strip directory component.
    slash_pos = raw.rfind("/")
    if slash_pos >= 0:
        raw = raw[slash_pos + 1:]
    bslash_pos = raw.rfind("\\")
    if bslash_pos >= 0:
        raw = raw[bslash_pos + 1:]
    # Strip extension.
    dot_pos = raw.rfind(".")
    if dot_pos > 0:
        raw = raw[:dot_pos]
    if raw.lower().startswith("sensor_"):
        raw = raw[len("sensor_"):]
    return raw


@functools.lru_cache(maxsize=64)
def infer_sensor_family(model_name: str) -> str:
    """Infer model family token (IDEAL/P1/N1/A2/...) from a model string."""

    stem = sensor_model_stem(model_name)
    if not stem:
        return ""
    if stem.lower() == DEFAULT_SENSOR_MODEL:
        return "IDEAL"
    return stem.split("_", 1)[0].upper()


def canonical_tip_material_profile(profile_name) -> str:
    """Canonicalize user-facing material profile aliases."""

    raw = str(profile_name or "").strip().lower()
    if not raw:
        return DEFAULT_TIP_MATERIAL_PROFILE

    for canonical_name, aliases in _TIP_MATERIAL_PROFILE_ALIASES.items():
        if raw in aliases:
            return canonical_name

    return DEFAULT_TIP_MATERIAL_PROFILE


def tip_material_profile_params(profile_name) -> dict[str, str]:
    """Return a copy of the material parameter block for a profile name."""

    canonical = canonical_tip_material_profile(profile_name)
    return dict(TIP_MATERIAL_PROFILE_PARAMS.get(canonical, TIP_MATERIAL_PROFILE_PARAMS[DEFAULT_TIP_MATERIAL_PROFILE]))


def tip_contact_params_for_material_profile(profile_name) -> dict[str, str]:
    """Return MuJoCo contact parameters derived from a material profile."""

    profile_params = tip_material_profile_params(profile_name)
    young = float(profile_params.get("young", "2.4e4"))
    damping = float(profile_params.get("damping", "0.06"))
    poisson = float(profile_params.get("poisson", "0.35"))
    solref, solimp = solref_solimp_from_material(
        young=young,
        damping=damping,
        poisson=poisson,
    )
    return {
        "solref": solref,
        "solimp": solimp,
        "friction": str(profile_params.get("friction", "1.35 0.2 0.0003")),
        "conaffinity": str(profile_params.get("conaffinity", "1")),
    }


def default_tip_material_profile_for_family(family_name: str) -> str:
    """Resolve default material profile by implemented sensor family."""

    family = infer_sensor_family(str(family_name or ""))
    if not family:
        family = "IDEAL"
    return str(TIP_MATERIAL_PROFILE_BY_FAMILY.get(family, DEFAULT_TIP_MATERIAL_PROFILE))


def solref_solimp_from_material(
    *,
    young: float,
    damping: float,
    poisson: float,
    tip_diameter_m: float | None = None,
    indentation_depth_m: float | None = None,
    timestep_s: float | None = None,
    effective_mass_kg: float | None = None,
    calibration_curves: Mapping[str, Sequence[tuple[float, float]]] | None = None,
) -> tuple[str, str]:
    """Calibrate MuJoCo contact impedance from material and runtime context.

    The mapping uses geometry- and timestep-aware stiffness dynamics so the
    same material tuple does not produce unrealistically similar contact across
    different robot scales or integration rates.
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

    y = min(max(y, CONTACT_IMPEDANCE_CALIBRATION_RANGE["young_min"]), CONTACT_IMPEDANCE_CALIBRATION_RANGE["young_max"])
    d = min(max(d, CONTACT_IMPEDANCE_CALIBRATION_RANGE["damping_min"]), CONTACT_IMPEDANCE_CALIBRATION_RANGE["damping_max"])
    p = min(max(p, CONTACT_IMPEDANCE_CALIBRATION_RANGE["poisson_min"]), CONTACT_IMPEDANCE_CALIBRATION_RANGE["poisson_max"])

    try:
        diameter = float(tip_diameter_m) if tip_diameter_m is not None else DEFAULT_TIP_DIAMETER_M
    except (TypeError, ValueError):
        diameter = DEFAULT_TIP_DIAMETER_M
    diameter = max(1e-5, diameter)
    radius = 0.5 * diameter

    try:
        depth = float(indentation_depth_m) if indentation_depth_m is not None else radius * DEFAULT_CONTACT_CALIBRATION_INDENTATION_RATIO
    except (TypeError, ValueError):
        depth = radius * DEFAULT_CONTACT_CALIBRATION_INDENTATION_RATIO
    depth = max(1e-6, depth)

    try:
        dt = float(timestep_s) if timestep_s is not None else DEFAULT_CONTACT_CALIBRATION_TIMESTEP_S
    except (TypeError, ValueError):
        dt = DEFAULT_CONTACT_CALIBRATION_TIMESTEP_S
    dt = max(1e-6, dt)

    try:
        mass = float(effective_mass_kg) if effective_mass_kg is not None else DEFAULT_CONTACT_CALIBRATION_EFFECTIVE_MASS_KG
    except (TypeError, ValueError):
        mass = DEFAULT_CONTACT_CALIBRATION_EFFECTIVE_MASS_KG
    mass = max(1e-6, mass)

    poisson_denom = max(1e-6, 1.0 - p * p)
    effective_modulus = y / poisson_denom
    contact_stiffness = 2.0 * effective_modulus * math.sqrt(max(radius * depth, 1e-12))
    stiffness_rate = contact_stiffness * (dt * dt) / mass

    # Calibrate by comparing against a fixed reference envelope so geometry,
    # mass, and timestep shifts remain observable in the mapped contact values.
    y_min = CONTACT_IMPEDANCE_CALIBRATION_RANGE["young_min"]
    y_max = CONTACT_IMPEDANCE_CALIBRATION_RANGE["young_max"]
    p_ref = 0.35
    p_ref_denom = max(1e-6, 1.0 - p_ref * p_ref)
    e_min = y_min / p_ref_denom
    e_max = y_max / p_ref_denom
    ref_radius = 0.5 * DEFAULT_TIP_DIAMETER_M
    ref_depth = max(1e-6, ref_radius * DEFAULT_CONTACT_CALIBRATION_INDENTATION_RATIO)
    k_min = 2.0 * e_min * math.sqrt(max(ref_radius * ref_depth, 1e-12))
    k_max = 2.0 * e_max * math.sqrt(max(ref_radius * ref_depth, 1e-12))
    ref_dt = DEFAULT_CONTACT_CALIBRATION_TIMESTEP_S
    ref_mass = DEFAULT_CONTACT_CALIBRATION_EFFECTIVE_MASS_KG
    rate_min = max(1e-9, k_min * (ref_dt * ref_dt) / ref_mass)
    rate_max = max(rate_min * 1.001, k_max * (ref_dt * ref_dt) / ref_mass)

    stiffness_norm = (math.log10(max(stiffness_rate, 1e-9)) - math.log10(rate_min)) / (
        math.log10(rate_max) - math.log10(rate_min)
    )
    stiffness_norm = min(max(stiffness_norm, 0.0), 1.0)
    damping_norm = d / max(1e-9, CONTACT_IMPEDANCE_CALIBRATION_RANGE["damping_max"])
    damping_norm = min(max(damping_norm, 0.0), 1.0)
    poisson_norm = p / max(1e-9, CONTACT_IMPEDANCE_CALIBRATION_RANGE["poisson_max"])
    poisson_norm = min(max(poisson_norm, 0.0), 1.0)

    solref_time = _piecewise_linear(_calibration_curve_points(calibration_curves, "solref_time"), stiffness_norm)
    solref_time += 0.004 * damping_norm * (1.0 - 0.45 * stiffness_norm)

    damping_driver = min(max(0.65 * damping_norm + 0.25 * stiffness_norm + 0.10 * poisson_norm, 0.0), 1.0)
    solref_dampratio = _piecewise_linear(
        _calibration_curve_points(calibration_curves, "solref_dampratio"),
        damping_driver,
    )

    solimp_a = _piecewise_linear(_calibration_curve_points(calibration_curves, "solimp_a"), stiffness_norm)
    solimp_b = _piecewise_linear(_calibration_curve_points(calibration_curves, "solimp_b"), stiffness_norm)
    solimp_c = _piecewise_linear(_calibration_curve_points(calibration_curves, "solimp_c"), stiffness_norm)
    solimp_c += 0.0011 * damping_norm * (1.0 - 0.50 * stiffness_norm)
    solimp_d = _piecewise_linear(_calibration_curve_points(calibration_curves, "solimp_d"), stiffness_norm)
    solimp_d += 0.05 * (1.0 - poisson_norm)

    # Keep hard validity bounds narrow and physically motivated for MuJoCo fields.
    solref_time = min(max(solref_time, 0.006), 0.060)
    solref_dampratio = min(max(solref_dampratio, 0.5), 1.45)
    solimp_a = min(max(solimp_a, 0.6), 0.995)
    solimp_b = min(max(solimp_b, 0.7), 0.999)
    solimp_c = min(max(solimp_c, 0.0005), 0.02)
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


def default_sensor_config_entry(
    model_name: str | None = None,
    *,
    channel: int | None = None,
    include_processor: bool = False,
) -> dict[str, object]:
    """Return a normalized base sensor config entry using canonical defaults."""

    from .constants import DEFAULT_SENSOR_CHANNEL

    model_token = canonical_sensor_model_name(str(model_name or DEFAULT_SENSOR_MODEL))
    if not model_token:
        model_token = DEFAULT_SENSOR_MODEL

    try:
        channel_idx = int(DEFAULT_SENSOR_CHANNEL if channel is None else channel)
    except (TypeError, ValueError):
        channel_idx = int(DEFAULT_SENSOR_CHANNEL)

    entry: dict[str, object] = {
        "model": str(model_token),
        "channel": max(0, channel_idx),
    }
    if include_processor:
        entry["processor"] = default_processor_for_model(str(model_token))
    return entry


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

    for canonical_name, aliases in _TIP_BODY_ALIASES.items():
        if raw in aliases:
            return canonical_name

    return DEFAULT_TIP_BODY_TYPE

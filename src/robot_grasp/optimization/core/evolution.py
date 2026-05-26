"""CMA-ES gene encoding, clipping, and evolution history tracking.

Role in runtime architecture:
    Provides low-level gene manipulation primitives used by the optimization
    engine: value clipping, unit-interval normalization, candidate-to-vector
    encoding/decoding, covariance projection, and per-individual evolution
    history recording.  Both the headless runner and the UI optimization
    mixin delegate to these functions.
Key collaborators:
    - ``robot_grasp.optimization.core.defaults`` (optimization-local constants)
    - ``robot_grasp.optimization.variables.registry`` (controller gene spec)
    - ``robot_grasp.robotics.sensing.defaults`` (tip body/material canonicalization)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
    - No imports from ``robot_grasp.ui`` are allowed in this module.
"""

from __future__ import annotations

import collections
from typing import Any, Sequence

import numpy as np

from robot_grasp.optimization.core import defaults as opt_defaults
from robot_grasp.optimization.variables.registry import (
    CONTROLLER_INTEGER_GENES,
    CONTROLLER_NUMERIC_GENES,
    controller_gene_search_bounds,
)
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.costs import (
    NOISE_QUALITY_PRESET_OPTIONS,
    canonical_noise_quality_preset,
)


def clip_range(
    lo: float,
    hi: float,
    hard_lo: float,
    hard_hi: float,
) -> tuple[float, float]:
    """Clip value range to [hard_lo, hard_hi] bounds, swapping if inverted."""
    clipped_lo = float(np.clip(float(lo), hard_lo, hard_hi))
    clipped_hi = float(np.clip(float(hi), hard_lo, hard_hi))
    if clipped_hi < clipped_lo:
        clipped_lo, clipped_hi = clipped_hi, clipped_lo
    return clipped_lo, clipped_hi


def _canonical_material_family_key(family_name: str | None) -> str:
    """Return canonical key for family-specific material range lookup."""
    token = str(family_name or "").strip()
    if token.lower() == "ideal":
        return "ideal"
    return token.upper()


def _coerce_float(value: object, fallback: float) -> float:
    """Convert value to float, falling back on parse failure."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


def _material_range_pair(raw_pair: object, fallback_range: tuple[float, float], hard_range: tuple[float, float]) -> tuple[float, float]:
    """Resolve one material min/max pair from a JSON-compatible payload."""
    fallback_lower = float(fallback_range[0])
    fallback_upper = float(fallback_range[1])
    raw_lower = fallback_lower
    raw_upper = fallback_upper
    if isinstance(raw_pair, dict):
        raw_lower = raw_pair.get("min", raw_pair.get("lo", raw_pair.get("lower", fallback_lower)))
        raw_upper = raw_pair.get("max", raw_pair.get("hi", raw_pair.get("upper", fallback_upper)))
    elif isinstance(raw_pair, (list, tuple)) and len(raw_pair) >= 2:
        raw_lower = raw_pair[0]
        raw_upper = raw_pair[1]
    return clip_range(
        _coerce_float(raw_lower, fallback_lower),
        _coerce_float(raw_upper, fallback_upper),
        float(hard_range[0]),
        float(hard_range[1]),
    )


def material_ranges_for_family(
    family: str | None,
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    """Resolve tip-material ranges for a sensor family from material config."""
    base_ranges = {
        "young": clip_range(young_range[0], young_range[1], opt_defaults.OPT_YOUNG_MIN, opt_defaults.OPT_YOUNG_MAX),
        "damping": clip_range(damping_range[0], damping_range[1], opt_defaults.OPT_DAMPING_MIN, opt_defaults.OPT_DAMPING_MAX),
        "poisson": clip_range(poisson_range[0], poisson_range[1], opt_defaults.OPT_POISSON_MIN, opt_defaults.OPT_POISSON_MAX),
    }
    if str(material_cfg.get("range_scope", "general")).strip().lower() != "specific":
        return base_ranges["young"], base_ranges["damping"], base_ranges["poisson"]

    family_ranges = material_cfg.get("family_ranges", {})
    if not isinstance(family_ranges, dict):
        return base_ranges["young"], base_ranges["damping"], base_ranges["poisson"]

    family_key = _canonical_material_family_key(family)
    raw_payload = family_ranges.get(family_key)
    if raw_payload is None:
        for candidate_key, candidate_payload in family_ranges.items():
            if _canonical_material_family_key(str(candidate_key)) == family_key:
                raw_payload = candidate_payload
                break
    if not isinstance(raw_payload, dict):
        return base_ranges["young"], base_ranges["damping"], base_ranges["poisson"]

    hard_ranges = {
        "young": (opt_defaults.OPT_YOUNG_MIN, opt_defaults.OPT_YOUNG_MAX),
        "damping": (opt_defaults.OPT_DAMPING_MIN, opt_defaults.OPT_DAMPING_MAX),
        "poisson": (opt_defaults.OPT_POISSON_MIN, opt_defaults.OPT_POISSON_MAX),
    }
    resolved_ranges = {}
    for range_name in ("young", "damping", "poisson"):
        raw_pair = raw_payload.get(range_name)
        if raw_pair is None:
            raw_pair = [
                raw_payload.get(f"{range_name}_min", base_ranges[range_name][0]),
                raw_payload.get(f"{range_name}_max", base_ranges[range_name][1]),
            ]
        resolved_ranges[range_name] = _material_range_pair(raw_pair, base_ranges[range_name], hard_ranges[range_name])
    return resolved_ranges["young"], resolved_ranges["damping"], resolved_ranges["poisson"]


def material_ranges_for_spec(
    families: Sequence[str] | None,
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    """Resolve plot/spec material bounds, unioning family-specific ranges."""
    if str(material_cfg.get("range_scope", "general")).strip().lower() != "specific":
        return material_ranges_for_family(None, young_range, damping_range, poisson_range, material_cfg)
    resolved = [
        material_ranges_for_family(family, young_range, damping_range, poisson_range, material_cfg)
        for family in list(families or [])
        if str(family).strip()
    ]
    if not resolved:
        return material_ranges_for_family(None, young_range, damping_range, poisson_range, material_cfg)
    young_bounds = [bounds[0] for bounds in resolved]
    damping_bounds = [bounds[1] for bounds in resolved]
    poisson_bounds = [bounds[2] for bounds in resolved]
    return (
        (float(min(pair[0] for pair in young_bounds)), float(max(pair[1] for pair in young_bounds))),
        (float(min(pair[0] for pair in damping_bounds)), float(max(pair[1] for pair in damping_bounds))),
        (float(min(pair[0] for pair in poisson_bounds)), float(max(pair[1] for pair in poisson_bounds))),
    )


def _material_preset_values(raw_presets: object) -> list[str]:
    """Return canonical tip material profile names from a JSON-compatible value."""
    if isinstance(raw_presets, str):
        raw_values = [part.strip() for part in raw_presets.split(",")]
    elif isinstance(raw_presets, (list, tuple, set)):
        raw_values = list(raw_presets)
    else:
        raw_values = []

    allowed_profiles = set(sensor_defaults.TIP_MATERIAL_PROFILE_OPTIONS)
    selected: list[str] = []
    seen: set[str] = set()
    for raw_value in raw_values:
        if not str(raw_value or "").strip():
            continue
        profile = sensor_defaults.canonical_tip_material_profile(raw_value)
        if profile not in allowed_profiles or profile in seen:
            continue
        selected.append(str(profile))
        seen.add(str(profile))
    if selected:
        return selected
    return [str(sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE)]


def material_presets_for_family(
    family: str | None,
    material_cfg: dict[str, Any],
) -> list[str]:
    """Resolve allowed material profile presets for a sensor family."""
    shared_presets = _material_preset_values(material_cfg.get("presets", []))
    if str(material_cfg.get("preset_scope", "general")).strip().lower() != "specific":
        return shared_presets

    family_presets = material_cfg.get("family_presets", {})
    if not isinstance(family_presets, dict):
        return shared_presets

    family_key = _canonical_material_family_key(family)
    raw_payload = family_presets.get(family_key)
    if raw_payload is None:
        for candidate_key, candidate_payload in family_presets.items():
            if _canonical_material_family_key(str(candidate_key)) == family_key:
                raw_payload = candidate_payload
                break
    if isinstance(raw_payload, dict):
        raw_payload = raw_payload.get("presets", [])
    if raw_payload is None:
        return shared_presets
    return _material_preset_values(raw_payload)


def sample_uniform(rng, lo, hi):
    """Sample a uniform random value between lo and hi."""
    return float(rng.uniform(float(lo), float(hi)))


def normalize_to_unit(value, lo, hi):
    """Normalize value to [0, 1] interval given bounds lo and hi."""
    lo_v = float(lo)
    hi_v = float(hi)
    if hi_v <= lo_v:
        return 0.0
    try:
        raw = float(value)
    except (TypeError, ValueError):
        return 0.0
    return float(np.clip((raw - lo_v) / (hi_v - lo_v), 0.0, 1.0))


def candidate_category_value(key, candidate):
    """Extract categorical value for key from candidate dict."""
    if str(key) == "sensor_group":
        return "+".join(sorted([str(v) for v in list(candidate.get("sensor_group", []) or [])]))
    return str(candidate.get(key, ""))


def build_optimization_evolution_spec(
    *,
    sensor_groups,
    families,
    young_range,
    damping_range,
    poisson_range,
    material_cfg,
    controller_cfg,
    noise_quality_cfg=None,
    evolve_family: bool = False,
):
    """Build optimization evolution spec."""
    numeric_bounds = {}
    categorical_values = {}
    tip_young_range, tip_damping_range, tip_poisson_range = material_ranges_for_spec(
        families,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
    )

    if str(material_cfg.get("mode", "continuous")) == "continuous" and bool(material_cfg.get("enabled", True)):
        numeric_bounds["young"] = (float(tip_young_range[0]), float(tip_young_range[1]))
        numeric_bounds["damping"] = (float(tip_damping_range[0]), float(tip_damping_range[1]))
        numeric_bounds["poisson"] = (float(tip_poisson_range[0]), float(tip_poisson_range[1]))

    family_tokens = []
    seen_families: set[str] = set()
    for family_name in list(families or []):
        family_token = "ideal" if str(family_name).strip().lower() == "ideal" else str(family_name).strip().upper()
        if not family_token or family_token in seen_families:
            continue
        family_tokens.append(family_token)
        seen_families.add(family_token)
    if bool(evolve_family) and len(family_tokens) > 1:
        categorical_values["family"] = list(family_tokens)

    sensor_group_tokens = ["+".join(sorted([str(v) for v in list(group or [])])) for group in list(sensor_groups or [])]
    sensor_group_tokens = [tok for tok in sensor_group_tokens if tok]
    if len(sensor_group_tokens) > 1:
        categorical_values["sensor_group"] = sorted(set(sensor_group_tokens))

    if str(material_cfg.get("mode", "continuous")) == "preset_subset" and bool(material_cfg.get("enabled", True)):
        presets = []
        for family_name in list(families or []):
            presets.extend(material_presets_for_family(str(family_name), material_cfg))
        if not presets:
            presets = material_presets_for_family(None, material_cfg)
        if len(presets) > 1:
            categorical_values["tip_material_profile"] = sorted(set(presets))

    if bool(material_cfg.get("enabled", True)):
        numeric_bounds["object_young"] = (float(young_range[0]), float(young_range[1]))
        numeric_bounds["object_damping"] = (float(damping_range[0]), float(damping_range[1]))
        numeric_bounds["object_poisson"] = (float(poisson_range[0]), float(poisson_range[1]))

    nq_cfg = dict(noise_quality_cfg or {})
    if bool(nq_cfg.get("coevolve", False)):
        presets = [
            str(canonical_noise_quality_preset(v))
            for v in list(nq_cfg.get("presets", []) or [])
            if str(v)
        ]
        presets = sorted({p for p in presets if p in NOISE_QUALITY_PRESET_OPTIONS})
        if len(presets) > 1:
            categorical_values["noise_quality_preset"] = presets

    opt_genes = set(controller_cfg.get("opt_genes", set())) if bool(controller_cfg.get("enabled", False)) else set()
    if bool(controller_cfg.get("enabled", False)):
        for gene in CONTROLLER_NUMERIC_GENES:
            if gene not in opt_genes:
                continue
            bounds = controller_cfg.get(gene)
            if not isinstance(bounds, (tuple, list)) or len(bounds) < 2:
                continue
            lo_v = float(bounds[0])
            hi_v = float(bounds[1])
            if hi_v <= lo_v:
                continue
            numeric_bounds[gene] = (lo_v, hi_v)

        if ("controller_type" in opt_genes) and (len(list(controller_cfg.get("types", []) or [])) > 1):
            categorical_values["controller_type"] = [str(v) for v in list(controller_cfg.get("types", []) or [])]
        if "controller_input_filter_method" in opt_genes:
            method_items = sorted(
                set(
                    [
                        str(opt_defaults.canonical_input_filter_method(v))
                        for v in list(controller_cfg.get("controller_input_filter_method", []) or [])
                    ]
                )
            )
            if len(method_items) > 1:
                categorical_values["controller_input_filter_method"] = method_items

    return {
        "numeric_bounds": numeric_bounds,
        "categorical_values": categorical_values,
    }


def record_optimization_individual_evolution(state, candidate, spec, evaluated_count, pop_size=1):
    """Record evolution history for an optimization individual into SharedState."""
    total = int(evaluated_count) + 1
    window_n = max(1, int(pop_size))
    numeric_bounds = dict(spec.get("numeric_bounds", {}) or {})
    categorical_values = dict(spec.get("categorical_values", {}) or {})

    candidate_family = str(candidate.get("family", "") or "")

    with state.lock:
        x_hist = getattr(state, "optimization_individual_index_history", None)
        if x_hist is None:
            return total
        maxlen = int(getattr(x_hist, "maxlen", 500) or 500)
        x_hist.append(float(total))
        fam_hist = getattr(state, "optimization_individual_family_history", None)
        if fam_hist is not None:
            fam_hist.append(candidate_family)

        numeric_hist = dict(getattr(state, "optimization_evolved_numeric_history", {}) or {})
        categorical_hist = dict(getattr(state, "optimization_evolved_categorical_fraction_history", {}) or {})
        window_hist = dict(getattr(state, "optimization_evolved_categorical_window_history", {}) or {})

        for key, (lo_v, hi_v) in numeric_bounds.items():
            series = numeric_hist.get(key)
            if series is None:
                series = collections.deque(maxlen=maxlen)
                numeric_hist[key] = series
            series.append(float(normalize_to_unit(candidate.get(key, lo_v), lo_v, hi_v)))

        for key, categories in categorical_values.items():
            chosen = candidate_category_value(key, candidate)
            window = window_hist.get(key)
            if window is None:
                window = collections.deque(maxlen=window_n)
                window_hist[key] = window
            window.append(str(chosen))
            n_window = len(window)

            key_hist = dict(categorical_hist.get(key, {}) or {})
            all_categories = sorted(set(list(categories or [])) | {str(chosen)})
            for category in all_categories:
                series = key_hist.get(category)
                if series is None:
                    series = collections.deque(maxlen=maxlen)
                    key_hist[category] = series
                count_in_window = sum(1 for v in window if v == str(category))
                series.append(float(count_in_window) / float(n_window))
            categorical_hist[key] = key_hist

        raw_cat_hist = dict(getattr(state, "optimization_evolved_categorical_raw_history", {}) or {})
        for key, categories in categorical_values.items():
            chosen = candidate_category_value(key, candidate)
            raw_series = raw_cat_hist.get(key)
            if raw_series is None:
                raw_series = collections.deque(maxlen=maxlen)
                raw_cat_hist[key] = raw_series
            raw_series.append(str(chosen))

        state.optimization_evolved_numeric_history = numeric_hist
        state.optimization_evolved_categorical_fraction_history = categorical_hist
        state.optimization_evolved_categorical_window_history = window_hist
        state.optimization_evolved_categorical_raw_history = raw_cat_hist

    return total


def clip_candidate(candidate):
    """Clip candidate gene values to valid optimization bounds."""
    out = dict(candidate)
    out["young"] = float(np.clip(float(out.get("young", opt_defaults.OPT_YOUNG_MIN)), opt_defaults.OPT_YOUNG_MIN, opt_defaults.OPT_YOUNG_MAX))
    out["damping"] = float(np.clip(float(out.get("damping", opt_defaults.OPT_DAMPING_MIN)), opt_defaults.OPT_DAMPING_MIN, opt_defaults.OPT_DAMPING_MAX))
    out["poisson"] = float(np.clip(float(out.get("poisson", opt_defaults.OPT_POISSON_MIN)), opt_defaults.OPT_POISSON_MIN, opt_defaults.OPT_POISSON_MAX))
    out["scenario_id"] = str(out.get("scenario_id", opt_defaults.DEFAULT_SCENARIO_ID))
    out["family"] = str(out.get("family", "ideal") or "ideal")
    if "tip_body" in out:
        out["tip_body"] = sensor_defaults.canonical_tip_body_type(out.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE))

    bounds_by_key = controller_gene_search_bounds()
    for key in CONTROLLER_NUMERIC_GENES:
        if key not in out or key not in bounds_by_key:
            continue
        lo_v, hi_v = bounds_by_key[key]
        fallback = out.get(key)
        if fallback is None:
            fallback = opt_defaults.optimization_preferences_defaults().get(key, lo_v)
        clipped = float(np.clip(float(fallback), float(lo_v), float(hi_v)))
        if key in CONTROLLER_INTEGER_GENES:
            out[key] = int(np.clip(int(round(clipped)), int(round(lo_v)), int(round(hi_v))))
        else:
            out[key] = float(clipped)

    if "controller_input_filter_method" in out:
        out["controller_input_filter_method"] = str(
            opt_defaults.canonical_input_filter_method(
                out.get("controller_input_filter_method", opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
            )
        )
    if "controller_type" in out:
        out["controller_type"] = str(out.get("controller_type", opt_defaults.DEFAULT_CONTROLLER_TYPE) or opt_defaults.DEFAULT_CONTROLLER_TYPE)

    if "tip_material_profile" in out:
        out["tip_material_profile"] = sensor_defaults.canonical_tip_material_profile(out.get("tip_material_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))

    if "noise_quality_preset" in out:
        out["noise_quality_preset"] = canonical_noise_quality_preset(out.get("noise_quality_preset"))

    for object_key, fallback, lo, hi in (
        ("object_young", opt_defaults.OPT_YOUNG_MIN, opt_defaults.OPT_YOUNG_MIN, opt_defaults.OPT_YOUNG_MAX),
        ("object_damping", opt_defaults.OPT_DAMPING_MIN, opt_defaults.OPT_DAMPING_MIN, opt_defaults.OPT_DAMPING_MAX),
        ("object_poisson", opt_defaults.OPT_POISSON_MIN, opt_defaults.OPT_POISSON_MIN, opt_defaults.OPT_POISSON_MAX),
    ):
        if object_key in out:
            out[object_key] = float(np.clip(float(out.get(object_key, fallback)), lo, hi))

    sensor_group = out.get("sensor_group", [])
    out["sensor_group"] = [str(name) for name in list(sensor_group or []) if str(name)]
    return out


def continuous_gene_specs(young_range, damping_range, poisson_range, material_cfg, controller_cfg, family=None, families=None):
    """Build continuous gene specs for one family or a selected-family union."""
    specs = []
    if family is None and families is not None:
        tip_young_range, tip_damping_range, tip_poisson_range = material_ranges_for_spec(
            families,
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
        )
    else:
        tip_young_range, tip_damping_range, tip_poisson_range = material_ranges_for_family(
            family,
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
        )
    if str(material_cfg.get("mode", "continuous")) == "continuous" and bool(material_cfg.get("enabled", True)):
        specs.extend(
            [
                {"key": "young", "lo": float(tip_young_range[0]), "hi": float(tip_young_range[1]), "integer": False},
                {"key": "damping", "lo": float(tip_damping_range[0]), "hi": float(tip_damping_range[1]), "integer": False},
                {"key": "poisson", "lo": float(tip_poisson_range[0]), "hi": float(tip_poisson_range[1]), "integer": False},
            ]
        )
    if bool(material_cfg.get("enabled", True)):
        specs.extend(
            [
                {"key": "object_young", "lo": float(young_range[0]), "hi": float(young_range[1]), "integer": False},
                {"key": "object_damping", "lo": float(damping_range[0]), "hi": float(damping_range[1]), "integer": False},
                {"key": "object_poisson", "lo": float(poisson_range[0]), "hi": float(poisson_range[1]), "integer": False},
            ]
        )

    if bool(controller_cfg.get("enabled", False)):
        opt_genes = set(controller_cfg.get("opt_genes", set()))
        for key in CONTROLLER_NUMERIC_GENES:
            if key in opt_genes and (key in controller_cfg):
                lo, hi = controller_cfg[key]
                specs.append({"key": key, "lo": float(lo), "hi": float(hi), "integer": key in CONTROLLER_INTEGER_GENES})
    return specs


def candidate_to_vector(candidate, specs):
    """Convert candidate dict to normalized numpy vector using gene specs."""
    out = []
    for spec in list(specs or []):
        key = str(spec.get("key"))
        lo = float(spec.get("lo", 0.0))
        hi = float(spec.get("hi", lo))
        span = max(1e-12, hi - lo)
        raw = float(candidate.get(key, lo))
        normalized = (raw - lo) / span
        out.append(float(np.clip(normalized, 0.0, 1.0)))
    return np.asarray(out, dtype=np.float64)


def vector_to_candidate(base_candidate, specs, vec):
    """Convert normalized numpy vector back to candidate dict using gene specs."""
    out = dict(base_candidate)
    arr = np.asarray(vec, dtype=np.float64).reshape(-1)
    for idx, spec in enumerate(list(specs or [])):
        if idx >= arr.size:
            break
        key = str(spec.get("key"))
        lo = float(spec.get("lo", -1e12))
        hi = float(spec.get("hi", 1e12))
        span = max(1e-12, hi - lo)
        unit = float(np.clip(float(arr[idx]), 0.0, 1.0))
        val = float(np.clip(lo + (unit * span), lo, hi))
        if bool(spec.get("integer", False)):
            out[key] = int(np.clip(int(round(val)), int(round(lo)), int(round(hi))))
        else:
            out[key] = float(val)
    return out


def psd_covariance(cov, diag_floor):
    """Project covariance matrix to positive semi-definite with eigenvalue floor."""
    cov_arr = np.asarray(cov, dtype=np.float64)
    if cov_arr.ndim != 2 or cov_arr.shape[0] != cov_arr.shape[1]:
        return None
    cov_sym = 0.5 * (cov_arr + cov_arr.T)
    eigvals, eigvecs = np.linalg.eigh(cov_sym)
    floor = float(max(1e-12, diag_floor))
    eigvals = np.maximum(eigvals, floor)
    return (eigvecs @ np.diag(eigvals) @ eigvecs.T).astype(np.float64)


def covariance_condition_number(cov):
    """Compute the condition number (kappa) of a covariance matrix.

    The condition number is the ratio of the largest eigenvalue to the
    smallest eigenvalue.  A high condition number indicates a degenerate
    (ill-conditioned) covariance distribution where the search ellipsoid
    is extremely elongated in one dimension.

    Returns ``float('inf')`` when the matrix is invalid or singular.
    """

    cov_arr = np.asarray(cov, dtype=np.float64)
    if cov_arr.ndim != 2 or cov_arr.shape[0] != cov_arr.shape[1]:
        return float("inf")
    if cov_arr.shape[0] == 0:
        return float("inf")
    cov_sym = 0.5 * (cov_arr + cov_arr.T)
    eigvals = np.linalg.eigvalsh(cov_sym)
    min_eig = float(np.min(eigvals))
    max_eig = float(np.max(eigvals))
    if min_eig <= 0.0:
        return float("inf")
    return float(max_eig / min_eig)

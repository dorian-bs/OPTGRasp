"""Build analysis-ready optimization result export sections.

Role in runtime architecture:
    Convert completed optimization candidates, fitness diagnostics, and
    scenario selections into JSON payload sections for saved result files.
Key collaborators:
    - ``robot_grasp.ui.dashboard.analysis.orchestration``
    - ``robot_grasp.config.scenarios``
    - ``robot_grasp.optimization.core.fitness``
Invariants and safety constraints:
    - Keep exports deterministic for fixed run inputs.
    - Do not include optimizer-internal CMA-ES tuning state in analysis exports.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
import math
from typing import Any

import numpy as np

from robot_grasp.config.scenarios import get_scenario, scenario_to_dict


FITNESS_OBJECTIVE_FORMULA = (
    "-(tracking_weight * mean_abs_error + overshoot_weight * mean_overshoot + "
    "smoothness_weight * smoothness_penalty + effort_weight * effort_penalty + "
    "cost_weight * manufacturing_cost_normalized)"
)

_OBJECTIVE_TERMS: tuple[tuple[str, str, str, float], ...] = (
    ("tracking", "mean_abs_error", "tracking_weight", 1.0),
    ("overshoot", "mean_overshoot", "overshoot_weight", 0.60),
    ("smoothness", "smoothness_penalty", "smoothness_weight", 0.25),
    ("effort", "effort_penalty", "effort_weight", 0.05),
    ("cost", "manufacturing_cost_normalized", "cost_weight", 0.0),
)

_QUALITY_FACTOR_KEYS: tuple[str, ...] = (
    "mean_abs_error",
    "mean_abs_ideal_input_gap",
    "mean_overshoot",
    "std_abs_error",
    "mean_abs_command",
    "mean_controller_compute_ms",
    "mean_abs_consecutive_diff",
    "smoothness_penalty",
    "effort_penalty",
    "manufacturing_cost_usd",
    "manufacturing_cost_normalized",
)


def to_jsonable(value: object) -> Any:
    """Return ``value`` converted to deterministic JSON-compatible builtins."""

    if isinstance(value, np.generic):
        return to_jsonable(value.item())
    if isinstance(value, np.ndarray):
        return to_jsonable(value.tolist())
    if isinstance(value, Mapping):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]
    if isinstance(value, set):
        return [to_jsonable(item) for item in sorted(value, key=lambda item: str(item))]
    if isinstance(value, float):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def fitness_weights_from_config(fitness_config: Mapping[str, Any]) -> dict[str, float]:
    """Return compact objective weights from a run-config fitness section."""

    source = _as_mapping(fitness_config)
    weights = {}
    for objective, _metric_key, weight_key, default in _OBJECTIVE_TERMS:
        weights[objective] = _finite_float(
            source.get(objective, source.get(weight_key)),
            default,
        )
    weights["warmup_skip_s"] = _finite_float(source.get("warmup_skip_s"), 0.05)
    return weights


def fitness_component_breakdown(
    metrics: Mapping[str, Any],
    weights: Mapping[str, float],
) -> dict[str, Any]:
    """Return raw quality factors and weighted penalty terms for one candidate."""

    metric_map = _as_mapping(metrics)
    weight_map = _as_mapping(weights)
    resolved_weights = {}
    quality_factors = {
        key: _finite_float(metric_map.get(key), 0.0)
        for key in _QUALITY_FACTOR_KEYS
    }
    weighted_penalties = {}
    for objective, metric_key, weight_key, default_weight in _OBJECTIVE_TERMS:
        weight = _finite_float(
            metric_map.get(weight_key, weight_map.get(objective, weight_map.get(weight_key))),
            default_weight,
        )
        resolved_weights[objective] = weight
        weighted_penalties[objective] = float(weight * quality_factors.get(metric_key, 0.0))

    total_penalty = float(sum(weighted_penalties.values()))
    return {
        "score_direction": "higher_is_better_negative_penalty",
        "objective_formula": FITNESS_OBJECTIVE_FORMULA,
        "quality_factors": quality_factors,
        "weights": resolved_weights,
        "weighted_penalties": weighted_penalties,
        "total_weighted_penalty": total_penalty,
        "score_from_components": float(-total_penalty),
    }


def enrich_candidate_rows(
    rows: Sequence[Mapping[str, Any]],
    weights: Mapping[str, float],
) -> list[dict[str, Any]]:
    """Return candidate rows with explicit fitness-component breakdowns."""

    enriched = []
    for row in rows:
        row_map = _as_mapping(row)
        metrics = dict(_as_mapping(row_map.get("metrics")))
        item = {
            "candidate": to_jsonable(dict(_as_mapping(row_map.get("candidate")))),
            "fitness": _finite_float(row_map.get("fitness"), float("-inf")),
            "metrics": to_jsonable(metrics),
            "fitness_components": fitness_component_breakdown(metrics, weights),
            "generation": _safe_int(row_map.get("generation"), 0),
        }
        if "batch_index" in row_map:
            item["batch_index"] = _safe_int(row_map.get("batch_index"), 0)
        enriched.append(item)
    return enriched


def build_fitness_component_summary(
    enriched_rows: Sequence[Mapping[str, Any]],
    weights: Mapping[str, float],
) -> dict[str, Any]:
    """Summarize final objective factors across the saved top candidates."""

    rows = [dict(_as_mapping(row)) for row in enriched_rows]
    fitness_values = [
        _finite_float(row.get("fitness"), float("nan"))
        for row in rows
        if math.isfinite(_finite_float(row.get("fitness"), float("nan")))
    ]
    return {
        "score_direction": "higher_is_better_negative_penalty",
        "objective_formula": FITNESS_OBJECTIVE_FORMULA,
        "weights": to_jsonable(dict(weights)),
        "best_candidate": dict(_as_mapping(rows[0].get("fitness_components"))) if rows else {},
        "top_candidates": {
            "count": int(len(rows)),
            "fitness": _numeric_stats(fitness_values),
            "quality_factor_stats": _quality_factor_stats(rows),
            "weighted_penalty_stats": _weighted_penalty_stats(rows),
        },
    }


def build_scenario_details(scenario_ids: Sequence[str]) -> list[dict[str, Any]]:
    """Return serialized scenario definitions with compact summaries."""

    details = []
    for raw_id in scenario_ids:
        requested_id = str(raw_id or "")
        scenario = get_scenario(requested_id)
        data = dict(scenario_to_dict(scenario))
        data["requested_scenario_id"] = requested_id
        data["duration_s"] = _scenario_duration_s(data)
        data["target_force_summary"] = _target_force_summary(data.get("force_targets"))
        details.append(to_jsonable(data))
    return details


def build_comparison_row(
    *,
    best_candidate_row: Mapping[str, Any] | None,
    search_space: Mapping[str, Any],
    evaluation_settings: Mapping[str, Any],
    fitness_weights: Mapping[str, float],
    generation_count: int,
    elapsed_seconds: float,
) -> dict[str, Any]:
    """Return one flat row suitable for CSV or Excel comparison tables."""

    best_row = _as_mapping(best_candidate_row)
    candidate = _as_mapping(best_row.get("candidate"))
    components = _as_mapping(best_row.get("fitness_components"))
    quality = _as_mapping(components.get("quality_factors"))
    penalties = _as_mapping(components.get("weighted_penalties"))
    search = _as_mapping(search_space)
    controller = _as_mapping(search.get("controller"))
    material = _as_mapping(search.get("materials"))
    sensing = _as_mapping(search.get("sensing"))
    eval_settings = _as_mapping(evaluation_settings)
    grasped_object = _as_mapping(eval_settings.get("grasped_object"))

    row = {
        "best_fitness": _finite_float(best_row.get("fitness"), float("nan")),
        "generation_count": int(generation_count),
        "elapsed_seconds": float(max(0.0, elapsed_seconds)),
        "selected_sensor_families": _cell(search.get("sensor_families")),
        "selected_sensor_groups": _cell(search.get("sensor_groups")),
        "selected_scenarios": _cell(search.get("scenarios")),
        "selected_controller_types": _cell(controller.get("types")),
        "selected_controller_genes": _cell(controller.get("optimized_genes")),
        "selected_input_filter_methods": _cell(_as_mapping(controller.get("ranges")).get("controller_input_filter_method")),
        "material_mode": str(material.get("mode", "")),
        "material_range_scope": str(material.get("range_scope", "")),
        "material_preset_scope": str(material.get("preset_scope", "")),
        "material_presets": _cell(material.get("presets")),
        "family_material_presets": _cell(material.get("family_presets")),
        "object_material_presets": _cell(material.get("object_presets")),
        "noise_quality_presets": _cell(sensing.get("noise_quality_presets")),
        "xml_file": str(eval_settings.get("xml_file", "")),
        "active_profile": str(eval_settings.get("active_profile", "")),
        "target_force_n": _finite_float(eval_settings.get("target_force_n"), 0.0),
        "object_shape": str(grasped_object.get("shape", "")),
        "object_size_preset": str(grasped_object.get("size_preset", "")),
        "object_mass_kg": _finite_float(grasped_object.get("mass_kg"), 0.0),
        "object_mesh": str(grasped_object.get("mesh", "")),
        "object_material_preset": str(grasped_object.get("material_preset", "")),
        "best_family": str(candidate.get("family", "")),
        "best_sensor_group": _cell(candidate.get("sensor_group")),
        "best_scenario_id": str(candidate.get("scenario_id", "")),
        "best_controller_type": str(candidate.get("controller_type", "")),
        "best_noise_quality_preset": str(candidate.get("noise_quality_preset", "")),
    }

    for objective in ("tracking", "overshoot", "smoothness", "effort", "cost"):
        row[f"fitness_weight_{objective}"] = _finite_float(fitness_weights.get(objective), 0.0)
        row[f"weighted_penalty_{objective}"] = _finite_float(penalties.get(objective), 0.0)
    for key in _QUALITY_FACTOR_KEYS:
        row[f"quality_{key}"] = _finite_float(quality.get(key), 0.0)
    for key in _candidate_parameter_columns():
        if key in candidate:
            row[f"best_{key}"] = _cell(candidate.get(key))
    return to_jsonable(row)


def _as_mapping(value: object) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    return {}


def _finite_float(value: object, default: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return float(default)
    return result if math.isfinite(result) else float(default)


def _safe_int(value: object, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _numeric_stats(values: Sequence[float]) -> dict[str, float | None]:
    finite_values = [float(v) for v in values if math.isfinite(float(v))]
    if not finite_values:
        return {"mean": None, "min": None, "max": None}
    return {
        "mean": float(sum(finite_values) / len(finite_values)),
        "min": float(min(finite_values)),
        "max": float(max(finite_values)),
    }


def _quality_factor_stats(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, float | None]]:
    stats = {}
    for key in _QUALITY_FACTOR_KEYS:
        values = []
        for row in rows:
            components = _as_mapping(_as_mapping(row).get("fitness_components"))
            quality = _as_mapping(components.get("quality_factors"))
            value = _finite_float(quality.get(key), float("nan"))
            if math.isfinite(value):
                values.append(value)
        stats[key] = _numeric_stats(values)
    return stats


def _weighted_penalty_stats(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, float | None]]:
    stats = {}
    for objective, _metric_key, _weight_key, _default in _OBJECTIVE_TERMS:
        values = []
        for row in rows:
            components = _as_mapping(_as_mapping(row).get("fitness_components"))
            penalties = _as_mapping(components.get("weighted_penalties"))
            value = _finite_float(penalties.get(objective), float("nan"))
            if math.isfinite(value):
                values.append(value)
        stats[objective] = _numeric_stats(values)
    return stats


def _scenario_duration_s(data: Mapping[str, Any]) -> float:
    keyframes = data.get("keyframes")
    if not isinstance(keyframes, Sequence):
        return 0.0
    times = []
    for frame in keyframes:
        if isinstance(frame, Sequence) and frame:
            value = _finite_float(frame[0], float("nan"))
            if math.isfinite(value):
                times.append(value)
    return float(max(times)) if times else 0.0


def _target_force_summary(force_targets: object) -> dict[str, float | None]:
    if not isinstance(force_targets, Sequence):
        return {"min_n": None, "max_n": None, "final_n": None}
    values = []
    for frame in force_targets:
        if isinstance(frame, Sequence) and len(frame) >= 2:
            value = _finite_float(frame[1], float("nan"))
            if math.isfinite(value):
                values.append(value)
    if not values:
        return {"min_n": None, "max_n": None, "final_n": None}
    return {"min_n": float(min(values)), "max_n": float(max(values)), "final_n": float(values[-1])}


def _cell(value: object) -> str | int | float | bool | None:
    jsonable = to_jsonable(value)
    if isinstance(jsonable, list):
        parts = []
        for item in jsonable:
            if isinstance(item, list):
                parts.append("+".join(str(sub_item) for sub_item in item))
            elif isinstance(item, dict):
                parts.append(json.dumps(item, sort_keys=True, separators=(",", ":")))
            else:
                parts.append(str(item))
        return "|".join(parts)
    if isinstance(jsonable, dict):
        return json.dumps(jsonable, sort_keys=True, separators=(",", ":"))
    return jsonable if isinstance(jsonable, (str, int, float, bool)) or jsonable is None else str(jsonable)


def _candidate_parameter_columns() -> tuple[str, ...]:
    return (
        "pid_kp",
        "pid_ki",
        "pid_kd",
        "mpc_q",
        "mpc_r",
        "mpc_lf",
        "mpc_ld",
        "mpc_horizon",
        "controller_sampling_rate_hz",
        "pre_contact_velocity_scale",
        "controller_input_filter_method",
        "controller_input_filter_alpha",
        "controller_input_filter_beta",
        "controller_input_filter_gamma",
        "young",
        "damping",
        "poisson",
        "tip_material_profile",
        "material_profile",
        "object_material_preset",
    )
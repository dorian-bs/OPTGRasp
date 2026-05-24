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
from pathlib import Path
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

PAPER_RESULT_SCHEMA_VERSION = 1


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


def build_paper_result_summary(
    payload: Mapping[str, Any],
    *,
    source_result_file: str,
    saved_at_utc: str,
) -> dict[str, Any]:
    """Return a compact optimization result payload for paper analysis."""

    payload_map = _as_mapping(payload)
    enriched_rows = _candidate_rows_from_payload(payload_map)
    best_rows_by_family = _best_rows_by_family(enriched_rows)
    best_overall = _best_row(enriched_rows)
    comparison_row = _as_mapping(payload_map.get("comparison_row"))
    fitness_weights = _paper_fitness_weights(payload_map)

    return to_jsonable(
        {
            "schema_version": PAPER_RESULT_SCHEMA_VERSION,
            "result_kind": "paper_optimization_summary",
            "source_result_file": str(source_result_file),
            "saved_name": str(Path(source_result_file).stem),
            "saved_at_utc": str(saved_at_utc),
            "score_direction": "higher_is_better_negative_penalty",
            "run": _paper_run_summary(payload_map, comparison_row),
            "fitness_weights": fitness_weights,
            "selected_parameters": _paper_selected_parameters(payload_map),
            "best_overall": _paper_candidate_summary(best_overall),
            "best_by_sensor_family": [
                _paper_candidate_summary(best_rows_by_family[family])
                for family in sorted(best_rows_by_family)
            ],
            "comparison_row": dict(comparison_row),
        }
    )


def _candidate_rows_from_payload(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    weights = _paper_fitness_weights(payload)
    rows = []
    for key in ("per_family_best_candidates", "best_candidates", "batch_best_candidates"):
        raw_rows = payload.get(key)
        if not _is_nonstring_sequence(raw_rows):
            continue
        for raw_row in raw_rows:
            row = _normalized_paper_candidate_row(raw_row, weights)
            if row:
                rows.append(row)

    best_candidate = _normalized_paper_candidate_row(payload.get("best_candidate"), weights)
    if best_candidate:
        rows.append(best_candidate)
    return rows


def _normalized_paper_candidate_row(
    value: object,
    weights: Mapping[str, float],
) -> dict[str, Any]:
    row = _as_mapping(value)
    if not row:
        return {}

    candidate = dict(_as_mapping(row.get("candidate")))
    if not candidate:
        candidate = {
            str(key): item
            for key, item in row.items()
            if key not in {"fitness", "metrics", "fitness_components", "generation", "batch_index"}
        }
    metrics = dict(_as_mapping(row.get("metrics")))
    components = dict(_as_mapping(row.get("fitness_components")))
    if not components:
        components = fitness_component_breakdown(metrics, weights)

    normalized = {
        "candidate": to_jsonable(candidate),
        "fitness": _finite_float(row.get("fitness"), float("-inf")),
        "metrics": to_jsonable(metrics),
        "fitness_components": to_jsonable(components),
        "generation": _safe_int(row.get("generation"), 0),
    }
    if "batch_index" in row:
        normalized["batch_index"] = _safe_int(row.get("batch_index"), 0)
    return normalized


def _best_rows_by_family(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    best_rows: dict[str, dict[str, Any]] = {}
    for row in rows:
        candidate = _as_mapping(_as_mapping(row).get("candidate"))
        family = str(candidate.get("family", "") or "").strip()
        if not family:
            continue
        current = best_rows.get(family)
        if current is None or _candidate_row_fitness(row) > _candidate_row_fitness(current):
            best_rows[family] = dict(row)
    return best_rows


def _best_row(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    best: dict[str, Any] = {}
    for row in rows:
        if not best or _candidate_row_fitness(row) > _candidate_row_fitness(best):
            best = dict(row)
    return best


def _candidate_row_fitness(row: Mapping[str, Any]) -> float:
    return _finite_float(_as_mapping(row).get("fitness"), float("-inf"))


def _paper_candidate_summary(row: Mapping[str, Any]) -> dict[str, Any]:
    row_map = _as_mapping(row)
    if not row_map:
        return {}
    candidate = dict(_as_mapping(row_map.get("candidate")))
    components = _as_mapping(row_map.get("fitness_components"))
    return {
        "family": str(candidate.get("family", "") or ""),
        "fitness": _candidate_row_fitness(row_map),
        "generation": _safe_int(row_map.get("generation"), 0),
        "solution": to_jsonable(candidate),
        "fitness_attributes": _paper_fitness_attributes(components),
    }


def _paper_fitness_attributes(components: Mapping[str, Any]) -> dict[str, Any]:
    component_map = _as_mapping(components)
    quality = _as_mapping(component_map.get("quality_factors"))
    weights = _as_mapping(component_map.get("weights"))
    penalties = _as_mapping(component_map.get("weighted_penalties"))
    objectives = {}
    for objective, metric_key, weight_key, default_weight in _OBJECTIVE_TERMS:
        weight = _finite_float(weights.get(objective, weights.get(weight_key)), default_weight)
        metric_value = _finite_float(quality.get(metric_key), 0.0)
        objectives[objective] = {
            "weight": weight,
            "quality_factor_key": metric_key,
            "quality_factor": metric_value,
            "weighted_penalty": _finite_float(penalties.get(objective), weight * metric_value),
        }
    return {
        "objective_formula": str(component_map.get("objective_formula", FITNESS_OBJECTIVE_FORMULA)),
        "objectives": objectives,
        "quality_factors": to_jsonable(dict(quality)),
        "weighted_penalties": to_jsonable(dict(penalties)),
        "total_weighted_penalty": _finite_float(component_map.get("total_weighted_penalty"), 0.0),
        "score_from_components": _finite_float(component_map.get("score_from_components"), 0.0),
    }


def _paper_run_summary(
    payload: Mapping[str, Any],
    comparison_row: Mapping[str, Any],
) -> dict[str, Any]:
    run_config = _as_mapping(payload.get("run_config"))
    return {
        "optimization_algorithm": str(run_config.get("algorithm", "") or ""),
        "population_size": _safe_int(run_config.get("population_size"), 0),
        "generations_requested": _safe_int(run_config.get("generations"), 0),
        "generations_completed": _safe_int(
            payload.get("generation_count", comparison_row.get("generation_count")),
            0,
        ),
        "elapsed_seconds": _finite_float(
            payload.get("elapsed_seconds", comparison_row.get("elapsed_seconds")),
            0.0,
        ),
        "parallel_workers": _safe_int(run_config.get("parallel_workers"), 0),
        "evaluation_backend": str(run_config.get("evaluation_backend", "") or ""),
        "seed": _safe_int(run_config.get("seed"), 0),
    }


def _paper_fitness_weights(payload: Mapping[str, Any]) -> dict[str, float]:
    weights = _as_mapping(payload.get("fitness_weights"))
    if weights:
        return fitness_weights_from_config(weights)
    run_config = _as_mapping(payload.get("run_config"))
    return fitness_weights_from_config(_as_mapping(run_config.get("fitness")))


def _paper_selected_parameters(payload: Mapping[str, Any]) -> dict[str, Any]:
    search_space = _as_mapping(payload.get("search_space"))
    run_config = _as_mapping(payload.get("run_config"))
    return to_jsonable(
        {
            "sensor_groups": search_space.get("sensor_groups", run_config.get("sensor_groups", [])),
            "sensor_families": search_space.get("sensor_families", run_config.get("families", [])),
            "scenarios": search_space.get("scenarios", run_config.get("scenarios", [])),
            "scenario_selection": payload.get("scenario_selection", {}),
            "controller": search_space.get("controller", run_config.get("controller_coevolution", {})),
            "materials": search_space.get("materials", run_config.get("material_coevolution", {})),
            "sensing": search_space.get("sensing", {}),
            "parameter_landscape": search_space.get("parameter_landscape", {}),
        }
    )


def _is_nonstring_sequence(value: object) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray))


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
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np

from .normalization import clamp_float


def compute_position_target_bounds_from_specs(
    specs: Iterable[Mapping[str, Any]],
    *,
    is_finger_spec: callable,
    min_abs_bound: float = 0.2,
    fallback_bounds: tuple[float, float] = (-1.0, 1.0),
) -> tuple[float, float]:
    """Infer symmetric position target bounds from active finger actuator specs."""
    finger_specs = [spec for spec in list(specs or []) if is_finger_spec(spec)]
    if not finger_specs:
        return (float(fallback_bounds[0]), float(fallback_bounds[1]))

    max_abs = 0.0
    for spec in finger_specs:
        lo = float(spec.get("min_value", -1.0))
        hi = float(spec.get("max_value", 1.0))
        max_abs = max(max_abs, abs(lo), abs(hi))

    max_abs = float(max(float(min_abs_bound), max_abs))
    return (-max_abs, max_abs)


def normalize_scenario_runtime_tuning_map(
    raw_tuning_map: Any,
    *,
    end_time_default: float,
    end_time_min: float,
    end_time_max: float,
    max_force_default: float,
    max_force_min: float,
    max_force_max: float,
) -> dict[str, dict[str, float]]:
    """Normalize persisted per-scenario tuning values to bounded numeric payloads."""
    parsed: dict[str, dict[str, float]] = {}
    if not isinstance(raw_tuning_map, dict):
        return parsed

    for raw_key, raw_value in raw_tuning_map.items():
        key = str(raw_key or "").strip()
        if not key or not isinstance(raw_value, dict):
            continue

        item: dict[str, float] = {}
        if "end_time_s" in raw_value:
            item["end_time_s"] = clamp_float(
                raw_value.get("end_time_s"),
                float(end_time_min),
                float(end_time_max),
                float(end_time_default),
            )
        if "max_force_n" in raw_value:
            item["max_force_n"] = clamp_float(
                raw_value.get("max_force_n"),
                float(max_force_min),
                float(max_force_max),
                float(max_force_default),
            )

        parsed[key] = item

    return parsed


def clamp_to_bounds(value: Any, bounds: tuple[float, float], fallback: float) -> float:
    """Clamp an arbitrary value against a provided low/high bound pair."""
    lo, hi = float(bounds[0]), float(bounds[1])
    return float(np.clip(clamp_float(value, lo, hi, fallback), lo, hi))

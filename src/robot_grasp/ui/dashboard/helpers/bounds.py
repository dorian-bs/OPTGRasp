"""Runtime module for robot_grasp.ui.dashboard.helpers.bounds.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Callable


def infer_position_target_bounds(
    specs: Iterable[Mapping[str, Any]],
    *,
    is_finger_spec: Callable[[Mapping[str, Any]], bool],
    min_abs: float = 0.2,
) -> tuple[float, float]:
    """Infer symmetric position-target limits from finger actuator specs.

    This function is intentionally strict and compact:
    - no caller-provided fallback bounds
    - malformed numeric values are ignored
    - empty or invalid specs fall back to +/- min_abs
    """
    max_abs = 0.0
    for spec in specs:
        if not is_finger_spec(spec):
            continue
        try:
            lo = float(spec.get("min_value", 0.0))
            hi = float(spec.get("max_value", 0.0))
        except (TypeError, ValueError):
            continue
        max_abs = max(max_abs, abs(lo), abs(hi))

    span = max(float(min_abs), float(max_abs))
    return (-span, span)


def sanitize_scenario_runtime_tuning(
    raw_tuning_map: Any,
    *,
    end_time_bounds: tuple[float, float],
    max_force_bounds: tuple[float, float],
) -> dict[str, dict[str, float]]:
    """Sanitize per-scenario runtime tuning to a strict two-field payload.

    Only dict entries are accepted, and only keys `end_time_s` / `max_force_n`
    are retained.
    """
    if not isinstance(raw_tuning_map, dict):
        return {}

    t_lo, t_hi = float(end_time_bounds[0]), float(end_time_bounds[1])
    f_lo, f_hi = float(max_force_bounds[0]), float(max_force_bounds[1])

    parsed: dict[str, dict[str, float]] = {}
    for scenario_id, values in raw_tuning_map.items():
        key = str(scenario_id).strip()
        if not key or not isinstance(values, dict):
            continue

        item: dict[str, float] = {}
        if "end_time_s" in values:
            try:
                raw_t = float(values["end_time_s"])
            except (TypeError, ValueError):
                raw_t = t_lo
            item["end_time_s"] = max(t_lo, min(t_hi, raw_t))

        if "max_force_n" in values:
            try:
                raw_f = float(values["max_force_n"])
            except (TypeError, ValueError):
                raw_f = f_lo
            item["max_force_n"] = max(f_lo, min(f_hi, raw_f))

        if item:
            parsed[key] = item

    return parsed

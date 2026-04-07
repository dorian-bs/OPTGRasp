"""Fitness scoring for optimization candidate evaluation.

Role in runtime architecture:
    Provides the shared multi-objective fitness aggregation used by both
    polling and event-driven candidate evaluation paths.  Decouples the
    scoring math from UIOptimizationMixin so the optimization package
    carries no direct UI dependency.
Key collaborators:
    - ``robot_grasp.optimization.core.defaults`` (weight defaults/bounds)
Invariants and safety constraints:
    - Fitness computation must be deterministic for identical inputs.
    - Weight clamping must respect the bounds defined in defaults.
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np

from robot_grasp.optimization.core import defaults as opt_defaults


# ---------------------------------------------------------------------------
# Weight resolution
# ---------------------------------------------------------------------------

def resolve_fitness_weights(source: object) -> dict[str, float]:
    """Extract and clamp fitness weights from *source* attributes.

    Falls back to ``opt_defaults`` for any missing attribute.
    """

    def _w(attr: str, default_name: str, min_name: str, max_name: str) -> float:
        raw = float(getattr(source, attr, getattr(opt_defaults, default_name)))
        lo = float(getattr(opt_defaults, min_name))
        hi = float(getattr(opt_defaults, max_name))
        return float(np.clip(raw, lo, hi))

    return {
        "error": _w(
            "optimization_fitness_error_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT",
            "OPTIMIZATION_FITNESS_ERROR_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_ERROR_WEIGHT_MAX",
        ),
        "ideal_input": _w(
            "optimization_fitness_ideal_input_similarity_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT",
            "OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MAX",
        ),
        "overshoot": _w(
            "optimization_fitness_overshoot_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT",
            "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX",
        ),
        "stability": _w(
            "optimization_fitness_stability_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT",
            "OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MAX",
        ),
        "command_effort": _w(
            "optimization_fitness_command_effort_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT",
            "OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MAX",
        ),
        "controller_compute": _w(
            "optimization_fitness_controller_compute_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT",
            "OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT_MAX",
        ),
        "noise_quality": _w(
            "optimization_fitness_noise_quality_weight",
            "DEFAULT_OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT",
            "OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT_MIN",
            "OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT_MAX",
        ),
    }


# ---------------------------------------------------------------------------
# Fitness aggregation
# ---------------------------------------------------------------------------

def compute_fitness_score(
    force_errors: Sequence[float],
    ideal_input_gaps: Sequence[float],
    overshoots: Sequence[float],
    command_efforts: Sequence[float],
    controller_compute_ms_values: Sequence[float],
    weights: dict[str, float],
) -> tuple[float, dict[str, Any]]:
    """Compute multi-objective fitness and per-metric diagnostics.

    Returns ``(fitness, metrics)`` where *fitness* is a negative-sum
    penalty score (higher = better) and *metrics* carries per-term
    breakdowns.
    """

    mean_error = float(np.mean(force_errors))
    mean_ideal_input_gap = float(np.mean(ideal_input_gaps)) if ideal_input_gaps else 0.0
    mean_overshoot = float(np.mean(overshoots)) if overshoots else 0.0
    std_abs_error = float(np.std(force_errors)) if len(force_errors) > 1 else 0.0
    mean_abs_command = float(np.mean(command_efforts)) if command_efforts else 0.0
    mean_controller_compute_ms = (
        float(np.mean(controller_compute_ms_values)) if controller_compute_ms_values else 0.0
    )

    errors_arr = np.array(force_errors)
    mean_abs_consecutive_diff = (
        float(np.mean(np.abs(np.diff(errors_arr)))) if len(errors_arr) > 1 else 0.0
    )

    error_weight = float(weights.get("error", 1.0))
    ideal_input_weight = float(weights.get("ideal_input", 0.35))
    overshoot_weight = float(weights.get("overshoot", 0.60))
    stability_weight = float(weights.get("stability", 0.20))
    command_effort_weight = float(weights.get("command_effort", 0.05))
    controller_compute_weight = float(weights.get("controller_compute", 0.0))
    noise_quality_weight = float(weights.get("noise_quality", 0.15))

    fitness = float(
        -(
            (error_weight * mean_error)
            + (ideal_input_weight * mean_ideal_input_gap)
            + (overshoot_weight * mean_overshoot)
            + (stability_weight * std_abs_error)
            + (command_effort_weight * mean_abs_command)
            + (controller_compute_weight * mean_controller_compute_ms)
            + (noise_quality_weight * mean_abs_consecutive_diff)
        )
    )

    metrics = {
        "mean_abs_error": mean_error,
        "mean_abs_ideal_input_gap": mean_ideal_input_gap,
        "mean_overshoot": mean_overshoot,
        "std_abs_error": std_abs_error,
        "mean_abs_command": mean_abs_command,
        "mean_controller_compute_ms": mean_controller_compute_ms,
        "mean_abs_consecutive_diff": mean_abs_consecutive_diff,
        "error_weight": error_weight,
        "ideal_input_weight": ideal_input_weight,
        "overshoot_weight": overshoot_weight,
        "stability_weight": stability_weight,
        "command_effort_weight": command_effort_weight,
        "controller_compute_weight": controller_compute_weight,
        "noise_quality_weight": noise_quality_weight,
    }

    return fitness, metrics


# ---------------------------------------------------------------------------
# Controller compute extraction
# ---------------------------------------------------------------------------

def controller_compute_stage_ms(debug_info: dict) -> float:
    """Extract controller compute duration estimate in milliseconds."""

    if not isinstance(debug_info, dict):
        return 0.0

    runtime_perf = debug_info.get("runtime_perf", {})
    if isinstance(runtime_perf, dict):
        stage_avg_ms = runtime_perf.get("stage_avg_ms", {})
        if isinstance(stage_avg_ms, dict):
            try:
                controller_advance_ms = float(stage_avg_ms.get("controller_advance", 0.0) or 0.0)
            except (TypeError, ValueError):
                controller_advance_ms = 0.0
            if np.isfinite(controller_advance_ms) and controller_advance_ms >= 0.0:
                return float(controller_advance_ms)

        stage_share_pct = runtime_perf.get("stage_share_pct", {})
        if isinstance(stage_share_pct, dict):
            try:
                controller_share_pct = float(stage_share_pct.get("controller_advance", 0.0) or 0.0)
            except (TypeError, ValueError):
                controller_share_pct = 0.0
            try:
                avg_loop_ms = float(
                    runtime_perf.get(
                        "avg_loop_ms",
                        debug_info.get("runtime_perf_avg_loop_ms", 0.0),
                    )
                    or 0.0
                )
            except (TypeError, ValueError):
                avg_loop_ms = 0.0
            if np.isfinite(controller_share_pct) and np.isfinite(avg_loop_ms):
                return float(max(0.0, avg_loop_ms * max(0.0, controller_share_pct) / 100.0))

    return 0.0

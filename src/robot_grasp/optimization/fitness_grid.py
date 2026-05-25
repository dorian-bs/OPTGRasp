"""Fitness-weight grid search helpers.

Role in runtime architecture:
    Enumerate fitness-weight grid configurations shared by dashboard and
    headless optimization entrypoints.
Key collaborators:
    - ``robot_grasp.optimization.core.defaults``
    - ``robot_grasp.ui.dashboard.analysis`` optimization mixins
Invariants and safety constraints:
    - Grid enumeration must be deterministic for a fixed preference payload.
    - Generated result-name fragments must stay filesystem-safe and readable.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import product
from typing import Any, Mapping

from robot_grasp.optimization.core import defaults as opt_defaults


FITNESS_GRID_SAMPLE_COUNT_MIN = 1
FITNESS_GRID_SAMPLE_COUNT_MAX = 101
DEFAULT_FITNESS_GRID_SAMPLE_COUNT = 1


@dataclass(frozen=True)
class FitnessGridComponent:
    """Describe one fitness-weight dimension that may be grid searched."""

    key: str
    label: str
    short_name: str
    weight_field: str
    min_field: str
    max_field: str
    sample_count_field: str
    default_value: float
    hard_min: float
    hard_max: float


FITNESS_GRID_COMPONENTS: tuple[FitnessGridComponent, ...] = (
    FitnessGridComponent(
        key="tracking",
        label="Tracking",
        short_name="trk",
        weight_field="optimization_fitness_tracking_weight",
        min_field="optimization_fitness_tracking_min",
        max_field="optimization_fitness_tracking_max",
        sample_count_field="optimization_fitness_tracking_samples",
        default_value=float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT),
        hard_min=float(opt_defaults.OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MIN),
        hard_max=float(opt_defaults.OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MAX),
    ),
    FitnessGridComponent(
        key="overshoot",
        label="Overshoot",
        short_name="ovr",
        weight_field="optimization_fitness_overshoot_weight",
        min_field="optimization_fitness_overshoot_min",
        max_field="optimization_fitness_overshoot_max",
        sample_count_field="optimization_fitness_overshoot_samples",
        default_value=float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT),
        hard_min=float(opt_defaults.OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN),
        hard_max=float(opt_defaults.OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX),
    ),
    FitnessGridComponent(
        key="smoothness",
        label="Smoothness",
        short_name="smo",
        weight_field="optimization_fitness_smoothness_weight",
        min_field="optimization_fitness_smoothness_min",
        max_field="optimization_fitness_smoothness_max",
        sample_count_field="optimization_fitness_smoothness_samples",
        default_value=float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT),
        hard_min=float(opt_defaults.OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MIN),
        hard_max=float(opt_defaults.OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MAX),
    ),
    FitnessGridComponent(
        key="effort",
        label="Effort",
        short_name="eff",
        weight_field="optimization_fitness_effort_weight",
        min_field="optimization_fitness_effort_min",
        max_field="optimization_fitness_effort_max",
        sample_count_field="optimization_fitness_effort_samples",
        default_value=float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT),
        hard_min=float(opt_defaults.OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MIN),
        hard_max=float(opt_defaults.OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MAX),
    ),
    FitnessGridComponent(
        key="cost",
        label="Cost",
        short_name="cost",
        weight_field="optimization_fitness_cost_weight",
        min_field="optimization_fitness_cost_min",
        max_field="optimization_fitness_cost_max",
        sample_count_field="optimization_fitness_cost_samples",
        default_value=float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT),
        hard_min=float(opt_defaults.OPTIMIZATION_FITNESS_COST_WEIGHT_MIN),
        hard_max=float(opt_defaults.OPTIMIZATION_FITNESS_COST_WEIGHT_MAX),
    ),
)


def _decimal_from_float(value: float) -> Decimal:
    """Convert a finite float to a stable decimal for grid enumeration."""

    return Decimal(str(round(float(value), 10)))


def _grid_float(value: Decimal | float) -> float:
    """Return a compact float value from a decimal grid point."""

    return float(round(float(value), 10))


def coerce_fitness_grid_sample_count(raw_value: Any, fallback: int = DEFAULT_FITNESS_GRID_SAMPLE_COUNT) -> int:
    """Return a bounded integer fitness-grid sample count."""

    try:
        requested = int(raw_value)
    except (TypeError, ValueError):
        requested = int(fallback)
    return int(max(FITNESS_GRID_SAMPLE_COUNT_MIN, min(FITNESS_GRID_SAMPLE_COUNT_MAX, requested)))


def _coerce_range_value(raw_value: Any, fallback: float, hard_min: float, hard_max: float) -> float:
    """Clamp one numeric range endpoint to its hard bounds."""

    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        value = float(fallback)
    return float(max(float(hard_min), min(float(hard_max), value)))


def fitness_grid_values(config: Mapping[str, Any], component: FitnessGridComponent) -> list[float]:
    """Return deterministic inclusive grid values for one fitness component."""

    fixed_value = _coerce_range_value(
        config.get(component.weight_field, component.default_value),
        component.default_value,
        component.hard_min,
        component.hard_max,
    )
    lo = _coerce_range_value(
        config.get(component.min_field, fixed_value),
        fixed_value,
        component.hard_min,
        component.hard_max,
    )
    hi = _coerce_range_value(
        config.get(component.max_field, fixed_value),
        fixed_value,
        component.hard_min,
        component.hard_max,
    )
    if hi < lo:
        lo, hi = hi, lo
    if abs(float(hi) - float(lo)) <= 1e-9:
        return [float(lo)]

    sample_count = coerce_fitness_grid_sample_count(
        config.get(component.sample_count_field, DEFAULT_FITNESS_GRID_SAMPLE_COUNT)
    )
    if sample_count <= 1:
        return [float(lo)]

    lo_dec = _decimal_from_float(lo)
    hi_dec = _decimal_from_float(hi)
    step_dec = (hi_dec - lo_dec) / Decimal(sample_count - 1)
    return [_grid_float(lo_dec + (step_dec * Decimal(index))) for index in range(sample_count)]


def build_fitness_grid(config: Mapping[str, Any]) -> list[dict[str, float]]:
    """Build all fitness-weight configurations from a preference payload."""

    value_sets = [fitness_grid_values(config, component) for component in FITNESS_GRID_COMPONENTS]
    entries: list[dict[str, float]] = []
    for values in product(*value_sets):
        entry = {
            component.weight_field: float(value)
            for component, value in zip(FITNESS_GRID_COMPONENTS, values, strict=True)
        }
        entries.append(entry)
    return entries


def _format_grid_value(value: float) -> str:
    """Format one fitness value for compact filenames and status text."""

    try:
        decimal_value = Decimal(str(round(float(value), 10))).normalize()
    except (InvalidOperation, TypeError, ValueError):
        decimal_value = Decimal("0")
    text = format(decimal_value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if not text:
        text = "0"
    return text.replace("-", "m").replace(".", "p")


def fitness_grid_result_stem(entry: Mapping[str, float]) -> str:
    """Return a result filename stem that names the active fitness weights."""

    tokens = []
    for component in FITNESS_GRID_COMPONENTS:
        value = float(entry.get(component.weight_field, component.default_value))
        tokens.append(f"{component.short_name}_{_format_grid_value(value)}")
    return "fitness_" + "__".join(tokens)


def fitness_grid_result_name(folder_name: str, entry: Mapping[str, float]) -> str:
    """Return the relative result name for one grid-search run."""

    folder = str(folder_name or "").strip() or "fitness_grid"
    return f"{folder}/{fitness_grid_result_stem(entry)}"


def fitness_grid_status_label(entry: Mapping[str, float]) -> str:
    """Return concise human-readable fitness weights for status text."""

    parts = []
    for component in FITNESS_GRID_COMPONENTS:
        value = float(entry.get(component.weight_field, component.default_value))
        parts.append(f"{component.key}={value:g}")
    return ", ".join(parts)
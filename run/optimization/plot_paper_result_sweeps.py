"""Generate paper-ready plots from optimization sweep summaries.

Role in runtime architecture:
    Offline analysis helper for paper figures; reads saved optimization JSON
    summaries and writes static matplotlib figures without running simulation.
Key collaborators:
    - `data/optimization_results/full_v2` and `fixed_v2` JSON exports
    - `docs/overleaf-paper-draft/paper_draft.tex` result placeholders
    - `robot_grasp.config.runtime_logging` for CLI diagnostics
Invariants and safety constraints:
    - Never mutates optimization result inputs.
    - Keeps plots tied to auditable CSV summaries written beside the figures.
    - Uses the headless Agg backend so generation works in CI or terminal-only runs.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.lines as mlines
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


logger = logging.getLogger(__name__)

DEFAULT_SOURCES = (
    "Full co-design=data/optimization_results/full_v2",
    "Fixed sensor=data/optimization_results/fixed_v2",
)
DEFAULT_OUTPUT_DIR = "docs/overleaf-paper-draft/generated_figures"

MATERIAL_COLORS = {
    "balanced": "#4c78a8",
    "force_tracking": "#f58518",
    "human_touch": "#54a24b",
    "passive_structural": "#b279a2",
    "soft_biomimetic": "#e45756",
    "unknown": "#8c8c8c",
}


@dataclass(frozen=True)
class ResultSource:
    """Store one labelled folder of JSON sweep results."""

    label: str
    path: Path


def _family_color(family: str) -> str:
    """Convert the project RGBA family palette into a matplotlib color."""
    from robot_grasp.robotics.sensing.constants import SENSOR_FAMILY_COLORS

    rgba = SENSOR_FAMILY_COLORS.get(str(family), (120, 120, 120, 255))
    red, green, blue, alpha = rgba
    return (red / 255.0, green / 255.0, blue / 255.0, alpha / 255.0)


def _safe_float(value: Any, default: float = math.nan) -> float:
    """Parse a finite float from loosely typed JSON values."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(parsed):
        return default
    return parsed


def _first_finite(*values: Any) -> float:
    """Return the first finite float parsed from candidate values."""
    for value in values:
        parsed = _safe_float(value)
        if math.isfinite(parsed):
            return parsed
    return math.nan


def _entry_solution(entry: dict[str, Any]) -> dict[str, Any]:
    """Return the solution/candidate dictionary from a result entry."""
    solution = entry.get("solution")
    if isinstance(solution, dict):
        return solution
    candidate = entry.get("candidate")
    if isinstance(candidate, dict):
        return candidate
    return {}


def _quality_factors(entry: dict[str, Any]) -> dict[str, Any]:
    """Return the quality-factor dictionary for a best-candidate entry."""
    for component_key in ("fitness_attributes", "fitness_components"):
        attributes = entry.get(component_key)
        if isinstance(attributes, dict):
            quality = attributes.get("quality_factors", {})
            if isinstance(quality, dict) and quality:
                return quality
    metrics = entry.get("metrics", {})
    if isinstance(metrics, dict):
        return metrics
    return {}


def _total_penalty(entry: dict[str, Any]) -> float:
    """Return total weighted penalty for gap plots, falling back to fitness sign."""
    for component_key in ("fitness_attributes", "fitness_components"):
        attributes = entry.get(component_key, {})
        if not isinstance(attributes, dict):
            continue
        total = _safe_float(attributes.get("total_weighted_penalty"))
        if math.isfinite(total):
            return total
    fitness = _safe_float(entry.get("fitness"))
    return -fitness if math.isfinite(fitness) else math.nan


def _tracking_cost_penalty(entry: dict[str, Any], tracking_weight: float, cost_weight: float) -> float:
    """Return weighted penalty using only tracking error and manufacturing-cost terms."""
    quality = _quality_factors(entry)
    tracking_error = _safe_float(quality.get("mean_abs_error"))
    cost_normalized = _safe_float(quality.get("manufacturing_cost_normalized"))
    if not math.isfinite(cost_normalized):
        cost_usd = _safe_float(quality.get("manufacturing_cost_usd"))
        if math.isfinite(cost_usd):
            # The paper uses the normalized cost proxy C_tilde = C_total / 100.
            cost_normalized = cost_usd / 100.0

    weighted_penalty = 0.0
    has_component = False
    if math.isfinite(tracking_weight) and abs(tracking_weight) > 1e-12:
        if not math.isfinite(tracking_error):
            return math.nan
        weighted_penalty += tracking_weight * tracking_error
        has_component = True
    if math.isfinite(cost_weight) and abs(cost_weight) > 1e-12:
        if not math.isfinite(cost_normalized):
            return math.nan
        weighted_penalty += cost_weight * cost_normalized
        has_component = True
    return weighted_penalty if has_component else math.nan


def _format_weight(value: float) -> str:
    """Format objective weights compactly for plot labels."""
    if not math.isfinite(value):
        return "?"
    if abs(value - round(value)) < 1e-9:
        return str(round(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _short_material_label(material: Any) -> str:
    """Return a compact material label that fits inside grid cells."""
    labels = {
        "balanced": "balanced",
        "force_tracking": "force-trk",
        "human_touch": "human",
        "passive_structural": "passive",
        "soft_biomimetic": "soft-bio",
    }
    return labels.get(str(material), str(material).replace("_", "-"))


def _material_color(material: Any) -> str:
    """Return the stable paper color assigned to a tip-material preset."""
    return MATERIAL_COLORS.get(str(material), MATERIAL_COLORS["unknown"])


def _ordered_unique(values: list[str]) -> list[str]:
    """Return values in first-seen order without duplicates."""
    return list(dict.fromkeys(values))


def _parse_source_spec(spec: str) -> ResultSource:
    """Parse `label=path` source CLI entries."""
    if "=" not in spec:
        path = (ROOT_DIR / spec).resolve()
        label = path.name.replace("_", " ").title()
        return ResultSource(label=label, path=path)

    label_text, path_text = spec.split("=", 1)
    label = label_text.strip()
    path = Path(path_text.strip())
    if not path.is_absolute():
        path = ROOT_DIR / path
    return ResultSource(label=label or path.name, path=path.resolve())


def _row_from_best(source: ResultSource, json_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    """Extract one best-overall row from a paper optimization summary."""
    best = data.get("best_overall", {})
    if not isinstance(best, dict) or not best:
        best = data.get("best_candidate", {})
    if not isinstance(best, dict):
        best = {}
    solution = _entry_solution(best)
    if not solution and isinstance(data.get("best_genome"), dict):
        solution = data["best_genome"]
    quality = _quality_factors(best if isinstance(best, dict) else {})
    weights = data.get("fitness_weights", {})
    if not isinstance(weights, dict):
        weights = {}
    component_summary = data.get("fitness_component_summary", {})
    if not weights and isinstance(component_summary, dict) and isinstance(component_summary.get("weights"), dict):
        weights = component_summary["weights"]
    run = data.get("run", {})
    if not isinstance(run, dict) or not run:
        run = data.get("run_config", {})
    if not isinstance(run, dict):
        run = {}
    comparison = data.get("comparison_row", {})
    if not isinstance(comparison, dict):
        comparison = {}

    tracking_weight = _safe_float(weights.get("tracking"))
    cost_weight = _safe_float(weights.get("cost"))
    objective_label = f"t{_format_weight(tracking_weight)} c{_format_weight(cost_weight)}"
    family = str(best.get("family") or solution.get("family") or comparison.get("best_family") or "unknown")
    noise = str(solution.get("noise_quality_preset") or comparison.get("best_noise_quality_preset") or "unknown")
    material = str(solution.get("tip_material_profile") or comparison.get("best_tip_material_profile") or "unknown")

    return {
        "mode": source.label,
        "source_folder": source.path.name,
        "source_file": json_path.name,
        "saved_name": str(data.get("saved_name") or json_path.stem),
        "objective_label": objective_label,
        "tracking_weight": tracking_weight,
        "cost_weight": cost_weight,
        "best_family": family,
        "best_noise_quality_preset": noise,
        "best_tip_material_profile": material,
        "best_fitness": _first_finite(best.get("fitness"), data.get("best_fitness"), comparison.get("best_fitness")),
        "best_generation": _safe_float(best.get("generation")),
        "total_weighted_penalty": _total_penalty(best),
        "mean_abs_error": _safe_float(quality.get("mean_abs_error")),
        "mean_abs_ideal_input_gap": _safe_float(quality.get("mean_abs_ideal_input_gap")),
        "mean_overshoot": _safe_float(quality.get("mean_overshoot")),
        "std_abs_error": _safe_float(quality.get("std_abs_error")),
        "smoothness_penalty": _safe_float(quality.get("smoothness_penalty")),
        "effort_penalty": _safe_float(quality.get("effort_penalty")),
        "mean_abs_command": _safe_float(quality.get("mean_abs_command")),
        "mean_controller_compute_ms": _safe_float(quality.get("mean_controller_compute_ms")),
        "manufacturing_cost_usd": _safe_float(quality.get("manufacturing_cost_usd")),
        "manufacturing_cost_normalized": _safe_float(quality.get("manufacturing_cost_normalized")),
        "object_young": _safe_float(solution.get("object_young")),
        "object_damping": _safe_float(solution.get("object_damping")),
        "object_poisson": _safe_float(solution.get("object_poisson")),
        "mpc_q": _safe_float(solution.get("mpc_q")),
        "mpc_r": _safe_float(solution.get("mpc_r")),
        "mpc_horizon": _safe_float(solution.get("mpc_horizon")),
        "controller_sampling_rate_hz": _safe_float(solution.get("controller_sampling_rate_hz")),
        "population_size": _safe_float(run.get("population_size")),
        "generations_completed": _first_finite(run.get("generations_completed"), data.get("generation_count"), run.get("generations")),
        "elapsed_seconds": _first_finite(run.get("elapsed_seconds"), data.get("elapsed_seconds")),
    }


def _family_rows_from_result(source: ResultSource, json_path: Path, data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract best-by-family rows for family competitiveness plots."""
    best_entries = data.get("best_by_sensor_family", [])
    if not isinstance(best_entries, list) or not best_entries:
        best_entries = data.get("per_family_best_candidates", [])
    if not isinstance(best_entries, list):
        return []

    weights = data.get("fitness_weights", {})
    tracking_weight = _safe_float(weights.get("tracking"))
    cost_weight = _safe_float(weights.get("cost"))
    objective_label = f"t{_format_weight(tracking_weight)} c{_format_weight(cost_weight)}"
    finite_penalties = [
        _tracking_cost_penalty(entry, tracking_weight, cost_weight)
        for entry in best_entries
        if isinstance(entry, dict)
    ]
    finite_penalties = [penalty for penalty in finite_penalties if math.isfinite(penalty)]
    best_penalty = min(finite_penalties) if finite_penalties else math.nan

    rows: list[dict[str, Any]] = []
    for entry in best_entries:
        if not isinstance(entry, dict):
            continue
        solution = _entry_solution(entry)
        quality = _quality_factors(entry)
        tracking_cost_penalty = _tracking_cost_penalty(entry, tracking_weight, cost_weight)
        rows.append({
            "mode": source.label,
            "source_folder": source.path.name,
            "source_file": json_path.name,
            "objective_label": objective_label,
            "tracking_weight": tracking_weight,
            "cost_weight": cost_weight,
            "family": str(entry.get("family") or solution.get("family") or "unknown"),
            "fitness": _safe_float(entry.get("fitness")),
            "total_weighted_penalty": _total_penalty(entry),
            "tracking_cost_weighted_penalty": tracking_cost_penalty,
            "tracking_cost_gap_to_best": (
                tracking_cost_penalty - best_penalty
                if math.isfinite(best_penalty) and math.isfinite(tracking_cost_penalty)
                else math.nan
            ),
            "mean_abs_error": _safe_float(quality.get("mean_abs_error")),
            "manufacturing_cost_usd": _safe_float(quality.get("manufacturing_cost_usd")),
            "noise_quality_preset": str(solution.get("noise_quality_preset") or "unknown"),
            "tip_material_profile": str(solution.get("tip_material_profile") or "unknown"),
            "generation": _safe_float(entry.get("generation")),
        })
    return rows


def load_result_rows(sources: list[ResultSource]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load best-overall and best-by-family rows from source folders."""
    summary_rows: list[dict[str, Any]] = []
    family_rows: list[dict[str, Any]] = []
    for source in sources:
        if not source.path.exists():
            raise FileNotFoundError(f"Result source does not exist: {source.path}")
        json_paths = sorted(source.path.glob("*.json"))
        if not json_paths:
            raise FileNotFoundError(f"No JSON results found in: {source.path}")
        for json_path in json_paths:
            with json_path.open("r", encoding="utf-8") as file_obj:
                data = json.load(file_obj)
            summary_rows.append(_row_from_best(source, json_path, data))
            family_rows.extend(_family_rows_from_result(source, json_path, data))
    return summary_rows, family_rows


def _write_csv(rows: list[dict[str, Any]], output_path: Path) -> None:
    """Write rows to CSV with stable field order."""
    if not rows:
        return
    field_names = list(rows[0].keys())
    with output_path.open("w", encoding="utf-8", newline="") as file_obj:
        writer = csv.DictWriter(file_obj, fieldnames=field_names)
        writer.writeheader()
        writer.writerows(rows)


def _objective_key(row: dict[str, Any]) -> tuple[str, float, float]:
    """Return the source/objective key used to collapse duplicate result files."""
    return (
        str(row.get("mode")),
        _safe_float(row.get("tracking_weight")),
        _safe_float(row.get("cost_weight")),
    )


def _deduplicate_objective_rows(
    summary_rows: list[dict[str, Any]],
    family_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep the lowest-penalty row for each source/objective pair."""
    selected_rows_by_key: dict[tuple[str, float, float], dict[str, Any]] = {}
    for row in summary_rows:
        key = _objective_key(row)
        current = selected_rows_by_key.get(key)
        if current is None:
            selected_rows_by_key[key] = row
            continue
        row_penalty = _safe_float(row.get("total_weighted_penalty"), default=math.inf)
        current_penalty = _safe_float(current.get("total_weighted_penalty"), default=math.inf)
        if row_penalty < current_penalty:
            selected_rows_by_key[key] = row

    selected_rows = [row for row in summary_rows if selected_rows_by_key.get(_objective_key(row)) is row]
    selected_files = {
        (str(row.get("mode")), str(row.get("source_folder")), str(row.get("source_file")))
        for row in selected_rows
    }
    selected_family_rows = [
        row for row in family_rows
        if (str(row.get("mode")), str(row.get("source_folder")), str(row.get("source_file"))) in selected_files
    ]
    return selected_rows, selected_family_rows


def _apply_paper_style() -> None:
    """Set a restrained plotting style for paper figures."""
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "font.size": 9,
        "axes.titlesize": 11,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.22,
        "grid.linewidth": 0.7,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })


def _save_figure(figure: plt.Figure, output_dir: Path, stem: str, formats: list[str]) -> list[Path]:
    """Save one figure in all requested formats."""
    saved_paths: list[Path] = []
    for extension in formats:
        output_path = output_dir / f"{stem}.{extension}"
        figure.savefig(output_path, bbox_inches="tight", facecolor="white")
        saved_paths.append(output_path)
    plt.close(figure)
    return saved_paths


def _finite_rows(rows: list[dict[str, Any]], required_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    """Filter rows that contain finite numeric values for every required key."""
    filtered: list[dict[str, Any]] = []
    for row in rows:
        if all(math.isfinite(_safe_float(row.get(key))) for key in required_keys):
            filtered.append(row)
    return filtered


def _select_named_mode(rows: list[dict[str, Any]], keyword: str, fallback_index: int) -> str | None:
    """Return the first mode containing a keyword, with positional fallback."""
    modes = _ordered_unique([str(row.get("mode")) for row in rows])
    for mode in modes:
        if keyword.lower() in mode.lower():
            return mode
    if 0 <= fallback_index < len(modes):
        return modes[fallback_index]
    return None


def _non_dominated_frontier(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return cost-error non-dominated rows sorted by cost."""
    sorted_rows = sorted(rows, key=lambda row: (_safe_float(row.get("manufacturing_cost_usd")), _safe_float(row.get("mean_abs_error"))))
    frontier: list[dict[str, Any]] = []
    best_error = math.inf
    for row in sorted_rows:
        error = _safe_float(row.get("mean_abs_error"))
        if error <= best_error + 1e-12:
            frontier.append(row)
            best_error = error
    return frontier


def _padded_axis_limits(values: list[float], minimum_floor: float | None = None) -> tuple[float, float]:
    """Return tight but readable axis limits for a finite value range."""
    finite_values = [float(value) for value in values if math.isfinite(float(value))]
    if not finite_values:
        return (0.0, 1.0)
    minimum = min(finite_values)
    maximum = max(finite_values)
    span = max(maximum - minimum, 1e-9)
    lower = minimum - 0.10 * span
    upper = maximum + 0.10 * span
    if minimum_floor is not None:
        lower = max(float(minimum_floor), lower)
    return lower, upper


def plot_cost_performance_frontier(rows: list[dict[str, Any]], output_dir: Path, formats: list[str]) -> list[Path]:
    """Plot the cost-performance frontier and all sweep optima."""
    plot_rows = _finite_rows(rows, ("manufacturing_cost_usd", "mean_abs_error", "tracking_weight", "cost_weight"))
    if not plot_rows:
        return []

    modes = _ordered_unique([str(row["mode"]) for row in plot_rows])
    marker_by_mode = {mode: marker for mode, marker in zip(modes, ("o", "s", "^", "D"), strict=False)}
    figure, axis = plt.subplots(figsize=(7.2, 4.6))

    for mode in modes:
        mode_rows = [row for row in plot_rows if row["mode"] == mode]
        for row in mode_rows:
            tracking_weight = _safe_float(row.get("tracking_weight"))
            cost_weight = _safe_float(row.get("cost_weight"))
            marker_size = 46.0 + 5.0 * tracking_weight + 20.0 * cost_weight
            axis.scatter(
                _safe_float(row.get("manufacturing_cost_usd")),
                _safe_float(row.get("mean_abs_error")),
                s=marker_size,
                marker=marker_by_mode.get(mode, "o"),
                color=_family_color(str(row.get("best_family"))),
                edgecolor="white",
                linewidth=0.8,
                alpha=0.88,
                zorder=3,
            )
        frontier = _non_dominated_frontier(mode_rows)
        if len(frontier) >= 2:
            axis.plot(
                [_safe_float(row.get("manufacturing_cost_usd")) for row in frontier],
                [_safe_float(row.get("mean_abs_error")) for row in frontier],
                color="#2f2f2f",
                linewidth=1.2,
                linestyle="--" if mode == modes[-1] else "-",
                alpha=0.62,
                zorder=2,
            )

    families = sorted({str(row.get("best_family")) for row in plot_rows})
    family_handles = [
        mpatches.Patch(color=_family_color(family), label=family)
        for family in families
    ]
    mode_handles = [
        mlines.Line2D([], [], color="#333333", marker=marker_by_mode[mode], linestyle="None", label=mode, markersize=6)
        for mode in modes
    ]
    first_legend = axis.legend(handles=family_handles, title="Selected family", loc="upper right", frameon=False)
    axis.add_artist(first_legend)
    axis.legend(handles=mode_handles, title="Search mode", loc="lower left", frameon=False)

    axis.set_title("Cost-performance Pareto fronts across objective-weight sweeps", fontweight="bold", fontsize=13, y=1.07, x=0.46)
    axis.set_xlabel("Manufacturing-cost proxy (USD)")
    axis.set_ylabel("Mean absolute force error")
    cost_values = [_safe_float(row.get("manufacturing_cost_usd")) for row in plot_rows]
    error_values = [_safe_float(row.get("mean_abs_error")) for row in plot_rows]
    axis.set_xlim(*_padded_axis_limits(cost_values, minimum_floor=0.0))
    axis.set_ylim(*_padded_axis_limits(error_values, minimum_floor=0.0))
    figure.tight_layout()
    return _save_figure(figure, output_dir, "cost_performance_frontier", formats)


def plot_objective_pressure_map(rows: list[dict[str, Any]], output_dir: Path, formats: list[str]) -> list[Path]:
    """Plot selected family, noise, material, error, and cost over the weight grid."""
    plot_rows = _finite_rows(rows, ("tracking_weight", "cost_weight", "mean_abs_error", "manufacturing_cost_usd"))
    if not plot_rows:
        return []

    modes = _ordered_unique([str(row["mode"]) for row in plot_rows])
    tracking_values = sorted({_safe_float(row.get("tracking_weight")) for row in plot_rows})
    cost_values = sorted({_safe_float(row.get("cost_weight")) for row in plot_rows})
    figure, axes = plt.subplots(1, len(modes), figsize=(5.1 * len(modes), 4.8), squeeze=False, sharey=True)

    for mode_index, mode in enumerate(modes):
        axis = axes[0][mode_index]
        mode_rows = [row for row in plot_rows if row["mode"] == mode]
        row_by_weights = {
            (_safe_float(row.get("tracking_weight")), _safe_float(row.get("cost_weight"))): row
            for row in mode_rows
        }
        for tracking_index, tracking_weight in enumerate(tracking_values):
            for cost_index, cost_weight in enumerate(cost_values):
                row = row_by_weights.get((tracking_weight, cost_weight))
                if row is None:
                    rectangle_color = "#f2f2f2"
                    label = "missing"
                else:
                    rectangle_color = _family_color(str(row.get("best_family")))
                    label = (
                        f"{row.get('best_family')} | {row.get('best_noise_quality_preset')} noise\n"
                        f"{_short_material_label(row.get('best_tip_material_profile'))}\n"
                        f"e={_safe_float(row.get('mean_abs_error')):.3f}\n"
                        f"${_safe_float(row.get('manufacturing_cost_usd')):.0f}"
                    )
                axis.add_patch(mpatches.Rectangle(
                    (cost_index - 0.5, tracking_index - 0.5),
                    1.0,
                    1.0,
                    facecolor=rectangle_color,
                    edgecolor="white",
                    linewidth=1.5,
                    alpha=0.92,
                ))
                axis.text(cost_index, tracking_index, label, ha="center", va="center", fontsize=6.0, color="#111111")

        axis.set_title(mode)
        axis.set_xlabel("Cost weight")
        axis.set_xticks(np.arange(len(cost_values)))
        axis.set_xticklabels([_format_weight(value) for value in cost_values])
        axis.set_yticks(np.arange(len(tracking_values)))
        axis.set_yticklabels([_format_weight(value) for value in tracking_values])
        axis.set_xlim(-0.5, len(cost_values) - 0.5)
        axis.set_ylim(-0.5, len(tracking_values) - 0.5)
        axis.grid(False)
    axes[0][0].set_ylabel("Tracking weight")
    figure.suptitle("Objective weights select complete sensing-material designs", y=1.01, fontsize=12, fontweight="bold")
    figure.tight_layout()
    return _save_figure(figure, output_dir, "objective_pressure_design_map", formats)


def plot_fixed_family_penalty_grid(
    summary_rows: list[dict[str, Any]],
    family_rows: list[dict[str, Any]],
    output_dir: Path,
    formats: list[str],
) -> list[Path]:
    """Plot one bar mini-chart per objective for full and fixed-family penalties."""
    full_mode = _select_named_mode(summary_rows, "full", 0)
    fixed_mode = _select_named_mode(family_rows, "fixed", 1)
    if full_mode is None or fixed_mode is None:
        return []

    full_rows = _finite_rows(
        [row for row in summary_rows if str(row.get("mode")) == full_mode],
        ("tracking_weight", "cost_weight", "total_weighted_penalty"),
    )
    fixed_rows = _finite_rows(
        [row for row in family_rows if str(row.get("mode")) == fixed_mode],
        ("tracking_weight", "cost_weight", "total_weighted_penalty"),
    )
    if not full_rows or not fixed_rows:
        return []

    observed_families = {str(row.get("family")) for row in fixed_rows}
    preferred_families = [family for family in ("A2", "H1", "N1", "R1") if family in observed_families]
    extra_families = sorted(observed_families.difference(preferred_families).difference({"unknown"}))
    families = preferred_families + extra_families
    if not families:
        return []

    tracking_values = sorted({_safe_float(row.get("tracking_weight")) for row in full_rows + fixed_rows})
    cost_values = sorted({_safe_float(row.get("cost_weight")) for row in full_rows + fixed_rows})
    tracking_plot_values = list(reversed(tracking_values))
    full_by_weights = {
        (_safe_float(row.get("tracking_weight")), _safe_float(row.get("cost_weight"))): row
        for row in full_rows
    }
    fixed_by_weights_family = {
        (_safe_float(row.get("tracking_weight")), _safe_float(row.get("cost_weight")), str(row.get("family"))): row
        for row in fixed_rows
    }

    # Normalize panel tint by the largest absolute full-vs-fixed gap in the grid.
    gap_magnitudes: list[float] = []
    for tracking_weight in tracking_values:
        for cost_weight in cost_values:
            full_row = full_by_weights.get((tracking_weight, cost_weight))
            full_penalty = _safe_float(full_row.get("total_weighted_penalty")) if full_row is not None else math.nan
            if not math.isfinite(full_penalty):
                continue
            fixed_penalties_for_objective = [
                _safe_float(fixed_row.get("total_weighted_penalty"))
                for family in families
                if (fixed_row := fixed_by_weights_family.get((tracking_weight, cost_weight, family))) is not None
            ]
            finite_fixed_penalties = [penalty for penalty in fixed_penalties_for_objective if math.isfinite(penalty)]
            if not finite_fixed_penalties:
                continue
            best_fixed_penalty = min(finite_fixed_penalties)
            gap_magnitudes.append(abs(best_fixed_penalty - full_penalty))
    max_gap = max(gap_magnitudes) if gap_magnitudes else 1.0
    finite_penalties = [
        _safe_float(row.get("total_weighted_penalty"))
        for row in full_rows + fixed_rows
        if math.isfinite(_safe_float(row.get("total_weighted_penalty")))
    ]
    y_upper = max(finite_penalties) * 1.12 if finite_penalties else 1.0

    figure, axes = plt.subplots(
        len(tracking_plot_values),
        len(cost_values),
        figsize=(2.15 * len(cost_values), 1.42 * len(tracking_plot_values)),
        squeeze=False,
        sharex=True,
        sharey=True,
    )
    fixed_positions = 1.7 + np.arange(len(families))
    for row_index, tracking_weight in enumerate(tracking_plot_values):
        for column_index, cost_weight in enumerate(cost_values):
            axis = axes[row_index][column_index]
            full_row = full_by_weights.get((tracking_weight, cost_weight))
            heights: list[float] = []
            colors: list[Any] = []
            labels: list[str] = []
            if full_row is None:
                heights.append(0.0)
                colors.append("#d9d9d9")
                labels.append("Full")
            else:
                heights.append(_safe_float(full_row.get("total_weighted_penalty")))
                colors.append(_family_color(str(full_row.get("best_family"))))
                labels.append("Full")

            fixed_entries: list[tuple[str, float]] = []
            for family in families:
                row = fixed_by_weights_family.get((tracking_weight, cost_weight, family))
                if row is None:
                    continue
                fixed_entries.append((family, _safe_float(row.get("total_weighted_penalty"))))

            full_penalty = _safe_float(full_row.get("total_weighted_penalty")) if full_row is not None else math.nan
            fixed_penalties = [penalty for _, penalty in fixed_entries if math.isfinite(penalty)]
            best_fixed_penalty = min(fixed_penalties) if fixed_penalties else math.nan
            if math.isfinite(full_penalty) and math.isfinite(best_fixed_penalty):
                gap = best_fixed_penalty - full_penalty
                intensity = min(abs(gap) / max(max_gap, 1e-12), 1.0)
                scale = 0.45
                offset = 0.95
                if gap >= 0.0:
                    # Full is better/equal: white-to-green tint scaled by gap magnitude.
                    axis.set_facecolor((offset - scale * intensity, 0.92, offset - 0.50 * intensity))
                else:
                    # Fixed is better: white-to-red tint scaled by gap magnitude.
                    axis.set_facecolor((0.92, offset - 0.50 * intensity, offset - 0.50 * intensity))
            else:
                axis.set_facecolor("#f7f7f7")

            for family, penalty in fixed_entries:
                heights.append(penalty)
                colors.append(_family_color(family))
                labels.append(family)

            positions = np.array([0.0, *fixed_positions[:len(fixed_entries)]], dtype=float)
            bars = axis.bar(positions, heights, color=colors, edgecolor="white", linewidth=0.55, width=0.72)
            if bars:
                bars[0].set_edgecolor("#222222")
                bars[0].set_linewidth(0.95)
                bars[0].set_hatch("///")
            finite_heights = [height for height in heights if math.isfinite(height)]
            if finite_heights:
                axis.axhline(
                    min(finite_heights),
                    color="#111111",
                    linewidth=1.0,
                    linestyle="-",
                    alpha=0.4,
                    zorder=4,
                )
            axis.set_xlim(-0.55, fixed_positions[-1] + 0.55)
            axis.set_ylim(0.0, y_upper)
            axis.grid(True, axis="y", alpha=0.22)
            axis.grid(False, axis="x")
            if row_index == 0:
                axis.set_title(f"c={_format_weight(cost_weight)}", fontsize=8)
            if column_index == 0:
                axis.set_ylabel(f"t={_format_weight(tracking_weight)}\nPenalty")
            if row_index == len(tracking_plot_values) - 1:
                axis.set_xticks(positions)
                axis.set_xticklabels(labels, rotation=45, ha="right", fontsize=7)
            else:
                axis.set_xticks(positions)
                axis.set_xticklabels([])

    family_handles = [mpatches.Patch(color=_family_color(family), label=family) for family in families]
    figure.legend(
        handles=family_handles,
        title="Bar color: sensor family",
        loc="upper center",
        bbox_to_anchor=(0.5, 0.985),
        ncol=max(1, len(family_handles)),
        frameon=False,
    )
    figure.suptitle("Penalty comparison: full vs fixed-family optima", y=1.035, fontsize=15, fontweight="bold")
    figure.tight_layout(rect=(0.0, 0.0, 1.0, 0.94))
    return _save_figure(figure, output_dir, "objective_penalty_family_bars", formats)


def plot_family_gap_distribution(rows: list[dict[str, Any]], output_dir: Path, formats: list[str]) -> list[Path]:
    """Plot how far each family is from the per-run best tracking+cost penalty."""
    plot_rows = _finite_rows(rows, ("tracking_cost_gap_to_best", "tracking_weight", "cost_weight"))
    if not plot_rows:
        return []

    modes = _ordered_unique([str(row["mode"]) for row in plot_rows])
    families = sorted({str(row["family"]) for row in plot_rows})
    figure, axes = plt.subplots(1, len(modes), figsize=(4.2 * len(modes), 4.0), squeeze=False, sharey=True)
    family_positions = {family: position for position, family in enumerate(families)}

    for mode_index, mode in enumerate(modes):
        axis = axes[0][mode_index]
        mode_rows = [row for row in plot_rows if row["mode"] == mode]
        for family in families:
            family_rows = [row for row in mode_rows if row["family"] == family]
            if not family_rows:
                continue
            position = family_positions[family]
            gaps = np.array([_safe_float(row.get("tracking_cost_gap_to_best")) for row in family_rows], dtype=float)
            axis.boxplot(
                [gaps],
                positions=[position],
                widths=0.46,
                patch_artist=True,
                showfliers=False,
                boxprops={"facecolor": _family_color(family), "alpha": 0.24, "edgecolor": _family_color(family)},
                medianprops={"color": "#222222", "linewidth": 1.1},
                whiskerprops={"color": _family_color(family)},
                capprops={"color": _family_color(family)},
            )
            for row_index, row in enumerate(family_rows):
                jitter = ((row_index % 5) - 2) * 0.035
                axis.scatter(
                    position + jitter,
                    _safe_float(row.get("tracking_cost_gap_to_best")),
                    s=32.0 + 10.0 * _safe_float(row.get("cost_weight")),
                    color=_family_color(family),
                    edgecolor="white",
                    linewidth=0.55,
                    alpha=0.82,
                    zorder=3,
                )
        axis.axhline(0.0, color="#111111", linewidth=0.8)
        axis.set_title(mode)
        axis.set_xticks(np.arange(len(families)))
        axis.set_xticklabels(families)
        axis.set_xlabel("Sensor family")
    axes[0][0].set_ylabel("Tracking+cost penalty gap to run winner")
    figure.suptitle("Family competitiveness", y=1.02, fontsize=15, fontweight="bold")
    figure.tight_layout()
    return _save_figure(figure, output_dir, "family_competitiveness_gaps", formats)


def plot_metric_profile(rows: list[dict[str, Any]], output_dir: Path, formats: list[str]) -> list[Path]:
    """Plot aggregated normalized quality-factor profiles by selected family."""
    metrics = (
        ("mean_abs_error", "tracking error"),
        ("mean_overshoot", "overshoot"),
        ("smoothness_penalty", "smoothness"),
        ("effort_penalty", "effort"),
        ("manufacturing_cost_normalized", "cost"),
    )
    plot_rows = _finite_rows(rows, tuple(metric_key for metric_key, _ in metrics))
    if not plot_rows:
        return []

    modes = _ordered_unique([str(row["mode"]) for row in plot_rows])
    metric_ranges: dict[str, tuple[float, float]] = {}
    for metric_key, _ in metrics:
        values = [_safe_float(row.get(metric_key)) for row in plot_rows]
        metric_ranges[metric_key] = (min(values), max(values))

    figure, axes = plt.subplots(1, len(modes), figsize=(4.8 * len(modes), 4.0), squeeze=False, sharey=True)
    metric_positions = np.arange(len(metrics))
    for mode_index, mode in enumerate(modes):
        axis = axes[0][mode_index]
        mode_rows = [row for row in plot_rows if row["mode"] == mode]
        families = sorted({str(row.get("best_family")) for row in mode_rows})
        for family in families:
            family_rows = [row for row in mode_rows if str(row.get("best_family")) == family]
            if not family_rows:
                continue
            normalized_matrix: list[list[float]] = []
            for row in family_rows:
                normalized_values: list[float] = []
                for metric_key, _ in metrics:
                    minimum, maximum = metric_ranges[metric_key]
                    value = _safe_float(row.get(metric_key))
                    normalized_values.append((value - minimum) / max(maximum - minimum, 1e-9))
                normalized_matrix.append(normalized_values)
            values = np.asarray(normalized_matrix, dtype=float)
            family_mean = np.nanmean(values, axis=0)
            family_low = np.nanpercentile(values, 25.0, axis=0)
            family_high = np.nanpercentile(values, 75.0, axis=0)
            color = _family_color(family)
            if len(family_rows) > 1:
                axis.fill_between(metric_positions, family_low, family_high, color=color, alpha=0.10, linewidth=0.0)
            axis.plot(
                metric_positions,
                family_mean,
                color=color,
                linewidth=2.4,
                marker="o",
                markersize=5.0,
                label=f"{family} (n={len(family_rows)})",
            )
        axis.set_title(mode)
        axis.set_xticks(metric_positions)
        axis.set_xticklabels([label for _, label in metrics], rotation=25, ha="right")
        axis.set_ylim(-0.05, 1.05)
        axis.set_xlabel("Quality factor, normalized within this dataset")
        axis.legend(loc="upper right", frameon=False, title="Mean; band=IQR", fontsize=7, title_fontsize=8)
    axes[0][0].set_ylabel("Lower is better")
    figure.suptitle("Quality-factor profiles summarized by selected family", y=1.02, fontsize=12, fontweight="bold")
    figure.tight_layout()
    return _save_figure(figure, output_dir, "quality_factor_profiles", formats)


def build_plots(summary_rows: list[dict[str, Any]], family_rows: list[dict[str, Any]], output_dir: Path, formats: list[str]) -> list[Path]:
    """Build all paper result figures and return written paths."""
    _apply_paper_style()
    output_dir.mkdir(parents=True, exist_ok=True)
    written_paths: list[Path] = []
    written_paths.extend(plot_cost_performance_frontier(summary_rows, output_dir, formats))
    written_paths.extend(plot_objective_pressure_map(summary_rows, output_dir, formats))
    written_paths.extend(plot_family_gap_distribution(family_rows, output_dir, formats))
    written_paths.extend(plot_fixed_family_penalty_grid(summary_rows, family_rows, output_dir, formats))
    written_paths.extend(plot_metric_profile(summary_rows, output_dir, formats))
    import explore_result_distributions_plotly as distribution_plots

    for image_format in formats:
        written_paths.extend(distribution_plots.build_exploration_plots(summary_rows, family_rows, output_dir, image_format))
    _write_csv(summary_rows, output_dir / "optimization_sweep_summary.csv")
    _write_csv(family_rows, output_dir / "optimization_family_competitiveness.csv")
    return written_paths


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for paper plotting."""
    parser = argparse.ArgumentParser(description="Generate paper plots from OPT optimization summary JSON files.")
    parser.add_argument(
        "--source",
        action="append",
        default=None,
        metavar="LABEL=PATH",
        help="Result folder to include. Defaults to the full_v2 and fixed_v2 paper folders.",
    )
    parser.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for generated figures and extracted CSV summaries.",
    )
    parser.add_argument(
        "--format",
        action="append",
        default=None,
        choices=("png", "pdf", "svg"),
        help="Output format. Repeat for multiple formats. Defaults to png.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the paper plot generation entrypoint."""
    from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event

    configure_runtime_logging(component="paper_result_plots")
    args = _parse_args()
    source_specs = args.source or list(DEFAULT_SOURCES)
    sources = [_parse_source_spec(spec) for spec in source_specs]
    output_dir = Path(str(args.output_dir))
    if not output_dir.is_absolute():
        output_dir = ROOT_DIR / output_dir
    formats = list(dict.fromkeys(args.format or ["png"]))

    log_event(
        logger,
        logging.INFO,
        "paper_result_plot_generation_start",
        "Generating paper result plots",
        source_count=len(sources),
        output_dir=str(output_dir),
        formats="|".join(formats),
    )
    summary_rows, family_rows = _deduplicate_objective_rows(*load_result_rows(sources))
    written_paths = build_plots(summary_rows, family_rows, output_dir, formats)
    log_event(
        logger,
        logging.INFO,
        "paper_result_plot_generation_done",
        "Generated paper result plots",
        summary_count=len(summary_rows),
        family_count=len(family_rows),
        figure_file_count=len(written_paths),
    )
    relative_paths = [str(path.relative_to(ROOT_DIR)) if path.is_relative_to(ROOT_DIR) else str(path) for path in written_paths]
    sys.stdout.write(json.dumps({"figures": relative_paths, "summary_rows": len(summary_rows)}, indent=2) + "\n")


if __name__ == "__main__":
    main()

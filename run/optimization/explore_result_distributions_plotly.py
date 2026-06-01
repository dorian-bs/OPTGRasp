"""Generate static Plotly distribution figures for optimization summaries.

Role in runtime architecture:
    Offline exploration helper; reads saved paper-style optimization summaries
    and writes final static figures for understanding result distributions.
Key collaborators:
    - `run.optimization.plot_paper_result_sweeps` row extraction helpers
    - `data/paper_results/track_10_new*` JSON exports
    - `docs/overleaf-paper-draft/generated_figures` paper static outputs
Invariants and safety constraints:
    - Never mutates optimization result inputs.
    - Labels `object_*` JSON parameters as contact-material overrides because they
      are mapped to runtime MuJoCo contact parameters before evaluation.
    - Uses `log_event()` for diagnostics and writes auditable CSV extracts.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import warnings
from pathlib import Path
from typing import Any

import pandas as pd
import plot_paper_result_sweeps as paper_rows
import plotly.express as px
import plotly.graph_objects as go

from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_DIR = "docs/overleaf-paper-draft/generated_figures"
PLOT_LABELS = {
    "sensor_search": "Sensor search",
    "sensor_family": "Sensor family",
    "candidate_sensor_family": "Sensor family",
    "noise_quality": "Noise preset",
    "tip_material": "Tip-material preset",
    "tracking_weight_label": "Tracking weight",
    "cost_weight_label": "Cost weight",
    "mean_abs_error": "Mean absolute force error",
    "manufacturing_cost_usd": "Manufacturing-cost proxy (USD)",
    "tracking_cost_gap_to_best": "Tracking+cost penalty gap to winner",
    "count": "Count",
    "category_type": "Category",
    "category": "Selected category",
    "proportion": "Share of selected optima",
}
NOISE_COLORS = {
    "low": "#72b7b2",
    "medium": "#bab0ac",
    "high": "#ff9da6",
    "unknown": "#8c8c8c",
}


def _format_weight(value: Any) -> str:
    """Return a compact string for objective-weight labels."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return "?"
    if not math.isfinite(parsed):
        return "?"
    if abs(parsed - round(parsed)) < 1e-9:
        return str(round(parsed))
    return f"{parsed:.2f}".rstrip("0").rstrip(".")


def _family_color_map(families: list[str]) -> dict[str, str]:
    """Build Plotly-compatible colors from the project family palette."""
    color_map: dict[str, str] = {}
    for family in families:
        red, green, blue, alpha = paper_rows._family_color(family)
        color_map[family] = f"rgba({round(red * 255)}, {round(green * 255)}, {round(blue * 255)}, {alpha:.3f})"
    return color_map


def _tip_material_color_map(materials: list[str]) -> dict[str, str]:
    """Build stable colors for tip-material preset categories."""
    return {material: paper_rows.MATERIAL_COLORS.get(material, paper_rows.MATERIAL_COLORS["unknown"]) for material in materials}


def _category_color_map(frame: pd.DataFrame) -> dict[str, str]:
    """Build stable colors for family, noise, and material comparison bars."""
    color_map: dict[str, str] = {}
    for category_type, type_frame in frame.groupby("category_type", dropna=False):
        categories = sorted({str(value) for value in type_frame["category"].dropna()})
        if category_type == "Sensor family":
            color_map.update(_family_color_map(categories))
        elif category_type == "Noise preset":
            color_map.update({category: NOISE_COLORS.get(category, NOISE_COLORS["unknown"]) for category in categories})
        elif category_type == "Tip-material preset":
            color_map.update(_tip_material_color_map(categories))
    return color_map


def _short_material_label(value: Any) -> str:
    """Return a compact label for material-preset grid cells."""
    labels = {
        "balanced": "balanced",
        "force_tracking": "force-trk",
        "human_touch": "human",
        "passive_structural": "passive",
        "soft_biomimetic": "soft-bio",
    }
    return labels.get(str(value), str(value).replace("_", "-"))


def _sorted_weight_labels(values: pd.Series, *, descending: bool = False) -> list[str]:
    """Return weight labels sorted by numeric value."""
    labels = sorted(
        {str(value) for value in values.dropna()},
        key=lambda item: float(item) if item != "?" else math.inf,
        reverse=descending,
    )
    return labels


def _prepare_summary_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Return a dataframe with analysis-friendly aliases and labels."""
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame = frame.rename(columns={
        "mode": "sensor_search",
        "best_family": "sensor_family",
        "best_noise_quality_preset": "noise_quality",
        "best_tip_material_profile": "tip_material",
        "object_young": "contact_young",
        "object_damping": "contact_damping",
        "object_poisson": "contact_poisson",
    })
    frame["tracking_weight_label"] = frame["tracking_weight"].map(_format_weight)
    frame["cost_weight_label"] = frame["cost_weight"].map(_format_weight)
    frame["objective"] = "trk " + frame["tracking_weight_label"] + " / cost " + frame["cost_weight_label"]
    frame["source"] = frame["source_folder"] + "/" + frame["source_file"]
    frame["run_index"] = range(1, len(frame) + 1)
    return frame


def _prepare_family_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Return a dataframe for best-by-family competitiveness exploration."""
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame = frame.rename(columns={
        "mode": "sensor_search",
        "family": "candidate_sensor_family",
        "noise_quality_preset": "noise_quality",
        "tip_material_profile": "tip_material",
    })
    frame["tracking_weight_label"] = frame["tracking_weight"].map(_format_weight)
    frame["cost_weight_label"] = frame["cost_weight"].map(_format_weight)
    frame["objective"] = "trk " + frame["tracking_weight_label"] + " / cost " + frame["cost_weight_label"]
    if "tracking_cost_gap_to_best" not in frame.columns and "penalty_gap_to_best" in frame.columns:
        frame["tracking_cost_gap_to_best"] = frame["penalty_gap_to_best"]
    return frame


def _save_figure(figure: go.Figure, output_dir: Path, name: str, image_format: str) -> Path:
    """Write a Plotly figure in a static image format and return the path."""
    output_path = output_dir / f"{name}.{image_format}"
    _finalize_static_figure(figure)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        figure.write_image(output_path, format=image_format, scale=2)
    return output_path


def _finalize_static_figure(figure: go.Figure) -> None:
    """Apply final static-image polish shared by all Plotly figures."""
    figure.for_each_annotation(lambda annotation: annotation.update(text=str(annotation.text).split("=", 1)[-1]))
    figure.update_layout(
        template="plotly_white",
        font={"family": "Arial", "size": 15, "color": "#1f2f4a"},
        title={"font": {"size": 24}, "x": 0.02, "xanchor": "left"},
        legend={"title": {"font": {"size": 16}}, "font": {"size": 15}},
        margin={"l": 70, "r": 35, "t": 95, "b": 75},
    )


def _proportion_comparison_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return long-form category proportions by sensor-search mode."""
    category_fields = (
        ("sensor_family", "Sensor family"),
        ("noise_quality", "Noise preset"),
        ("tip_material", "Tip-material preset"),
    )
    rows: list[pd.DataFrame] = []
    for field, label in category_fields:
        if field not in frame.columns:
            continue
        counts = frame.groupby(["sensor_search", field], dropna=False).size().reset_index(name="count")
        counts = counts.rename(columns={field: "category"})
        totals = counts.groupby("sensor_search")["count"].transform("sum")
        counts["proportion"] = counts["count"] / totals
        counts["category_type"] = label
        counts["percent_label"] = counts["proportion"].map(lambda value: f"{value:.0%}")
        rows.append(counts)
    if not rows:
        return pd.DataFrame()
    return pd.concat(rows, ignore_index=True)


def plot_material_preset_distribution(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write count distributions for selected tip-material presets."""
    required = ["sensor_search", "tip_material", "sensor_family", "tracking_weight_label", "cost_weight_label"]
    material_frame = frame.dropna(subset=required)
    if material_frame.empty:
        return None
    counts = (
        material_frame.groupby(["sensor_search", "tip_material", "sensor_family", "tracking_weight_label", "cost_weight_label"], dropna=False)
        .size()
        .reset_index(name="count")
    )
    color_map = _family_color_map(sorted(counts["sensor_family"].dropna().unique()))
    figure = px.bar(
        counts,
        x="tip_material",
        y="count",
        color="sensor_family",
        facet_col="sensor_search",
        barmode="group",
        color_discrete_map=color_map,
        hover_data=["tracking_weight_label", "cost_weight_label"],
        labels=PLOT_LABELS,
        title="Distribution of selected tip-material presets",
    )
    figure.update_xaxes(title="Tip-material preset", categoryorder="total descending")
    figure.update_yaxes(title="Selected optimum count", dtick=1)
    return _save_figure(figure, output_dir, "material_preset_count_distribution", image_format)


def plot_selected_design_proportions(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write stacked proportion bars for selected design categories by search mode."""
    proportion_frame = _proportion_comparison_frame(frame)
    if proportion_frame.empty:
        return None
    figure = px.bar(
        proportion_frame,
        x="sensor_search",
        y="proportion",
        color="category",
        facet_col="category_type",
        text="percent_label",
        barmode="stack",
        color_discrete_map=_category_color_map(proportion_frame),
        category_orders={"category_type": ["Sensor family", "Noise preset", "Tip-material preset"]},
        hover_data={"count": True, "proportion": ":.1%", "percent_label": False},
        labels=PLOT_LABELS,
        title="Selected design proportions by sensor-search mode",
    )
    figure.update_traces(textposition="inside", textfont_size=13)
    figure.update_yaxes(tickformat=".0%", range=[0.0, 1.0], title="Share of selected optima")
    figure.update_xaxes(title="")
    figure.update_layout(width=1180, height=520, legend_title_text="Selected category")
    return _save_figure(figure, output_dir, "selected_design_proportion_comparison", image_format)


def plot_material_preset_weight_heatmap(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write selected material presets over the tracking/cost weight grid."""
    required = [
        "tip_material",
        "sensor_family",
        "tracking_weight_label",
        "cost_weight_label",
        "sensor_search",
        "mean_abs_error",
        "manufacturing_cost_usd",
    ]
    material_frame = frame.dropna(subset=required)
    if material_frame.empty:
        return None
    counts = (
        material_frame.groupby(
            [
                "sensor_search",
                "tip_material",
                "sensor_family",
                "noise_quality",
                "tracking_weight_label",
                "cost_weight_label",
            ],
            dropna=False,
        )
        .agg(
            count=("tip_material", "size"),
            mean_abs_error=("mean_abs_error", "mean"),
            manufacturing_cost_usd=("manufacturing_cost_usd", "mean"),
        )
        .reset_index()
    )
    counts["material_label"] = counts["tip_material"].map(_short_material_label)
    figure = px.scatter(
        counts,
        x="cost_weight_label",
        y="tracking_weight_label",
        color="tip_material",
        symbol="sensor_family",
        size="count",
        text="material_label",
        facet_col="sensor_search",
        category_orders={
            "cost_weight_label": _sorted_weight_labels(counts["cost_weight_label"]),
            "tracking_weight_label": _sorted_weight_labels(counts["tracking_weight_label"], descending=True),
        },
        hover_data={
            "count": True,
            "noise_quality": True,
            "mean_abs_error": ":.4f",
            "manufacturing_cost_usd": ":.1f",
            "material_label": False,
        },
        title="Selected tip-material preset at each tracking/cost weight",
        labels={
            **PLOT_LABELS,
            "cost_weight_label": "Cost weight",
            "tracking_weight_label": "Tracking weight",
            "tip_material": "Tip-material preset",
            "sensor_family": "Sensor family",
            "count": "Count",
        },
    )
    figure.update_traces(
        marker={"sizemin": 18, "line": {"width": 0.8, "color": "white"}},
        textfont_size=10,
        textposition="middle center",
    )
    figure.update_xaxes(type="category", showgrid=True)
    figure.update_yaxes(type="category", showgrid=True)
    figure.update_layout(height=520, width=1180)
    return _save_figure(figure, output_dir, "material_preset_weight_grid_distribution", image_format)


def plot_design_flow(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write a parallel-categories view of categorical design choices."""
    required = ["sensor_search", "sensor_family", "noise_quality", "tip_material", "tracking_weight_label", "cost_weight_label"]
    flow_frame = frame.dropna(subset=required)
    if flow_frame.empty:
        return None
    figure = px.parallel_categories(
        flow_frame,
        dimensions=required,
        color="mean_abs_error",
        color_continuous_scale="Viridis_r",
        labels={
            **PLOT_LABELS,
            "sensor_search": "Sensor search",
            "sensor_family": "Sensor family",
            "noise_quality": "Noise preset",
            "tip_material": "Tip-material preset",
            "tracking_weight_label": "Tracking weight",
            "cost_weight_label": "Cost weight",
            "mean_abs_error": "Tracking error",
        },
        title="Categorical design-choice flow colored by tracking error",
    )
    figure.update_layout(width=1180, height=560)
    return _save_figure(figure, output_dir, "categorical_design_flow_parallel_categories", image_format)


def plot_selection_sunburst(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write a sunburst count view of selected design anatomy."""
    required = ["sensor_search", "sensor_family", "noise_quality", "tip_material"]
    sunburst_frame = frame.dropna(subset=required)
    if sunburst_frame.empty:
        return None
    figure = px.sunburst(
        sunburst_frame,
        path=required,
        values=None,
        color="tip_material",
        color_discrete_map=_tip_material_color_map(sorted(sunburst_frame["tip_material"].dropna().unique())),
        hover_data=["objective", "manufacturing_cost_usd", "source"],
        labels=PLOT_LABELS,
        title="Selected design anatomy counts by tip-material preset",
    )
    figure.update_layout(width=850, height=700)
    return _save_figure(figure, output_dir, "selected_design_anatomy_sunburst", image_format)


def plot_family_gap_distribution(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write static family gap distributions from best-by-family rows."""
    required = ["candidate_sensor_family", "tracking_cost_gap_to_best", "sensor_search"]
    gap_frame = frame.dropna(subset=required)
    if gap_frame.empty:
        return None
    families = sorted(gap_frame["candidate_sensor_family"].dropna().unique())
    color_map = _family_color_map(families)
    figure = px.strip(
        gap_frame,
        x="candidate_sensor_family",
        y="tracking_cost_gap_to_best",
        color="candidate_sensor_family",
        facet_col="sensor_search",
        color_discrete_map=color_map,
        hover_data=["objective", "noise_quality", "tip_material", "mean_abs_error", "manufacturing_cost_usd", "source_file"],
        labels=PLOT_LABELS,
        title="Best-by-family tracking+cost gaps for every objective setting",
    )
    figure.update_traces(jitter=0.28, marker={"size": 8, "opacity": 0.78})
    figure.update_layout(yaxis_title="Tracking+cost penalty gap to winner")
    figure.add_hline(y=0.0, line_width=1, line_dash="dot", line_color="#333333")
    return _save_figure(figure, output_dir, "best_by_family_gap_strip_distribution", image_format)


def plot_metric_correlation(frame: pd.DataFrame, output_dir: Path, image_format: str) -> Path | None:
    """Write a correlation heatmap for metrics, controllers, families, and materials."""
    numeric_columns = [
        column
        for column in (
            "tracking_weight",
            "cost_weight",
            "mean_abs_error",
            "manufacturing_cost_usd",
            "mpc_q",
            "mpc_r",
            "mpc_horizon",
            "controller_sampling_rate_hz",
        )
        if column in frame.columns
    ]
    correlation_frame = frame[numeric_columns].apply(pd.to_numeric, errors="coerce")
    indicator_frames: list[pd.DataFrame] = []
    if "sensor_family" in frame.columns:
        families = frame["sensor_family"].astype(str).value_counts().head(4).index
        indicator_frames.append(pd.DataFrame({f"family:{family}": (frame["sensor_family"].astype(str) == family).astype(float) for family in families}))
    if "tip_material" in frame.columns:
        materials = frame["tip_material"].astype(str).value_counts().head(4).index
        indicator_frames.append(pd.DataFrame({
            f"material:{_short_material_label(material)}": (frame["tip_material"].astype(str) == material).astype(float)
            for material in materials
        }))
    if indicator_frames:
        correlation_frame = pd.concat([correlation_frame, *indicator_frames], axis="columns")
    correlation_frame = correlation_frame.dropna(axis="columns", how="all")
    correlation_frame = correlation_frame.loc[:, correlation_frame.nunique(dropna=True) > 1]
    if correlation_frame.shape[1] < 2:
        return None
    corr = correlation_frame.corr(numeric_only=True)
    figure = px.imshow(
        corr,
        zmin=-1.0,
        zmax=1.0,
        color_continuous_scale="RdBu_r",
        text_auto=".2f",
        labels={"color": "Correlation"},
        title="Correlation map across objectives, metrics, controllers, families, and materials",
    )
    figure.update_layout(width=1180, height=980)
    return _save_figure(figure, output_dir, "numeric_metric_correlation_heatmap", image_format)


def build_exploration_plots(
    summary_rows: list[dict[str, Any]],
    family_rows: list[dict[str, Any]],
    output_dir: Path,
    image_format: str,
) -> list[Path]:
    """Build all static exploratory distribution plots."""
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_frame = _prepare_summary_frame(summary_rows)
    family_frame = _prepare_family_frame(family_rows)
    paper_rows._write_csv(summary_frame.to_dict("records"), output_dir / "summary_distribution_rows.csv")
    paper_rows._write_csv(family_frame.to_dict("records"), output_dir / "family_distribution_rows.csv")

    maybe_paths = [
        plot_material_preset_distribution(summary_frame, output_dir, image_format),
        plot_metric_correlation(summary_frame, output_dir, image_format),
    ]
    return [path for path in maybe_paths if path is not None]


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for Plotly distribution exploration."""
    parser = argparse.ArgumentParser(description="Generate static Plotly distribution figures for optimization summaries.")
    parser.add_argument(
        "--source",
        action="append",
        default=None,
        metavar="LABEL=PATH",
        help="Result folder to include. Defaults to the two track_10_new paper-result folders.",
    )
    parser.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for static figures and extracted CSV summaries.",
    )
    parser.add_argument(
        "--format",
        default="png",
        choices=("png", "svg", "pdf"),
        help="Static image format for generated Plotly figures. Defaults to png.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the static distribution plotting entrypoint."""
    configure_runtime_logging(component="optimization_distribution_plots")
    args = _parse_args()
    source_specs = args.source or list(paper_rows.DEFAULT_SOURCES)
    sources = [paper_rows._parse_source_spec(spec) for spec in source_specs]
    output_dir = Path(str(args.output_dir))
    if not output_dir.is_absolute():
        output_dir = paper_rows.ROOT_DIR / output_dir

    log_event(
        logger,
        logging.INFO,
        "optimization_distribution_plot_generation_start",
        "Generating static optimization distribution plots",
        source_count=len(sources),
        output_dir=str(output_dir),
    )
    summary_rows, family_rows = paper_rows.load_result_rows(sources)
    written_paths = build_exploration_plots(summary_rows, family_rows, output_dir, str(args.format))
    log_event(
        logger,
        logging.INFO,
        "optimization_distribution_plot_generation_done",
        "Generated static optimization distribution plots",
        summary_count=len(summary_rows),
        family_count=len(family_rows),
        figure_count=len(written_paths),
    )
    relative_paths = [
        str(path.relative_to(paper_rows.ROOT_DIR)) if path.is_relative_to(paper_rows.ROOT_DIR) else str(path)
        for path in written_paths
    ]
    sys.stdout.write(json.dumps({"figures": relative_paths, "summary_rows": len(summary_rows)}, indent=2) + "\n")


if __name__ == "__main__":
    main()

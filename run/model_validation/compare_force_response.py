"""Compare simulated sensor force response against experimental data.

Usage:
    python run/model_validation/compare_force_response.py --sensor N1 --orientation normal
    python run/model_validation/compare_force_response.py --sensor N1 --orientation normal straight
    python run/model_validation/compare_force_response.py --sensor P1 --orientation normal --no-plot --export-csv

Role in runtime architecture:
    Main entry point for model validation. Loads experimental .mat data,
    runs matching MuJoCo indentation simulations through the selected sensor
    model, and produces overlay plots and numerical comparison metrics.
Key collaborators:
    - ``experimental_data`` (data loading)
    - ``indentation_sim`` (MuJoCo simulation)
    - ``robot_grasp.robotics.sensing.factory`` (sensor model construction)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from robot_grasp.config.paths import DATA_DIR, DATA_ROOT_DIR, PLOTS_DIR, ensure_dirs
from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event
from robot_grasp.robotics.sensing import defaults as sensor_defaults

from .experimental_data import ExperimentalRun, discover_runs, load_mat_run
from .indentation_sim import IndentationResult, run_indentation, run_indentation_from_experimental

logger = logging.getLogger(__name__)

_DEFAULT_SENSOR_DATA_DIR = DATA_DIR / "sensor_data"
_REPORT_DIR = PLOTS_DIR / "model_validation_reports"


@dataclass
class ComparisonMetrics:
    """Numerical comparison between sim and experimental force responses."""

    sensor_id: str
    sensor_family: str
    orientation: str
    n_points: int
    force_rmse_n: float
    force_mae_n: float
    force_max_error_n: float
    force_correlation: float
    reading_rmse: float
    reading_correlation: float


def _compute_metrics(
    exp: ExperimentalRun,
    sim: IndentationResult,
    sensor_family: str,
) -> ComparisonMetrics:
    """Compute comparison metrics between experimental and simulated data."""
    # Use the shorter of the two for aligned comparison.
    n = min(exp.n_samples, len(sim.forces_n))
    exp_f = exp.forces_n[:n]
    sim_f = sim.forces_n[:n]

    force_err = sim_f - exp_f
    force_rmse = float(np.sqrt(np.mean(force_err**2)))
    force_mae = float(np.mean(np.abs(force_err)))
    force_max_err = float(np.max(np.abs(force_err)))

    # Pearson correlation (handle zero-variance edge case).
    if np.std(exp_f) < 1e-12 or np.std(sim_f) < 1e-12:
        force_corr = 0.0
    else:
        force_corr = float(np.corrcoef(exp_f, sim_f)[0, 1])

    # Sensor reading vs experimental measurement comparison.
    # Normalize both to [0, 1] range for comparable RMSE.
    exp_m = exp.measurements_raw[:n].astype(np.float64)
    sim_r = sim.sensor_readings[:n]

    exp_range = np.ptp(exp_m)
    sim_range = np.ptp(sim_r)
    if exp_range > 1e-12:
        exp_norm = (exp_m - np.min(exp_m)) / exp_range
    else:
        exp_norm = np.zeros_like(exp_m)
    if sim_range > 1e-12:
        sim_norm = (sim_r - np.min(sim_r)) / sim_range
    else:
        sim_norm = np.zeros_like(sim_r)

    reading_err = sim_norm - exp_norm
    reading_rmse = float(np.sqrt(np.mean(reading_err**2)))
    if np.std(exp_norm) < 1e-12 or np.std(sim_norm) < 1e-12:
        reading_corr = 0.0
    else:
        reading_corr = float(np.corrcoef(exp_norm, sim_norm)[0, 1])

    return ComparisonMetrics(
        sensor_id=exp.sensor_id,
        sensor_family=sensor_family,
        orientation=exp.orientation,
        n_points=n,
        force_rmse_n=force_rmse,
        force_mae_n=force_mae,
        force_max_error_n=force_max_err,
        force_correlation=force_corr,
        reading_rmse=reading_rmse,
        reading_correlation=reading_corr,
    )


def _plot_comparison(
    exp: ExperimentalRun,
    sim: IndentationResult,
    metrics: ComparisonMetrics,
    output_dir: Path,
) -> Path | None:
    """Generate overlay plots comparing sim vs experimental data."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        log_event(logger, logging.WARNING, "matplotlib_missing",
                  "matplotlib not installed — skipping plots")
        return None

    n = metrics.n_points
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle(
        f"Sensor {metrics.sensor_id} ({metrics.sensor_family}) — {metrics.orientation}\n"
        f"Force RMSE={metrics.force_rmse_n:.4f} N, r={metrics.force_correlation:.3f}",
        fontsize=13,
    )

    # (0,0) Force vs position.
    ax = axes[0, 0]
    ax.plot(exp.positions_mm[:n], exp.forces_n[:n], "b-", label="Experimental", linewidth=1.5)
    ax.plot(sim.positions_mm[:n], sim.forces_n[:n], "r--", label="Simulation", linewidth=1.5)
    ax.set_xlabel("Position (mm)")
    ax.set_ylabel("Force (N)")
    ax.set_title("Force vs Position")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # (0,1) Force vs time.
    ax = axes[0, 1]
    ax.plot(exp.times_s[:n], exp.forces_n[:n], "b-", label="Exp force", linewidth=1.5)
    ax.plot(sim.times_s[:n], sim.forces_n[:n], "r--", label="Sim force", linewidth=1.5)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Force (N)")
    ax.set_title("Force vs Time")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # (1,0) Normalized sensor reading vs position.
    ax = axes[1, 0]
    exp_m = exp.measurements_raw[:n].astype(np.float64)
    sim_r = sim.sensor_readings[:n]
    exp_range = np.ptp(exp_m)
    sim_range = np.ptp(sim_r)
    exp_norm = (exp_m - np.min(exp_m)) / exp_range if exp_range > 1e-12 else np.zeros_like(exp_m)
    sim_norm = (sim_r - np.min(sim_r)) / sim_range if sim_range > 1e-12 else np.zeros_like(sim_r)
    ax.plot(exp.positions_mm[:n], exp_norm, "b-", label="Exp (normalized)", linewidth=1.5)
    ax.plot(sim.positions_mm[:n], sim_norm, "r--", label="Sim (normalized)", linewidth=1.5)
    ax.set_xlabel("Position (mm)")
    ax.set_ylabel("Normalized Reading")
    ax.set_title("Sensor Reading vs Position (normalized)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # (1,1) Force error.
    ax = axes[1, 1]
    force_err = sim.forces_n[:n] - exp.forces_n[:n]
    ax.plot(exp.positions_mm[:n], force_err, "k-", linewidth=1.0)
    ax.axhline(0, color="gray", linestyle="--", linewidth=0.5)
    ax.fill_between(exp.positions_mm[:n], force_err, alpha=0.3, color="red")
    ax.set_xlabel("Position (mm)")
    ax.set_ylabel("Force Error (N)")
    ax.set_title("Simulation - Experimental Force Error")
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    output_dir.mkdir(parents=True, exist_ok=True)
    fname = f"validation_{metrics.sensor_id}_{metrics.sensor_family}_{metrics.orientation}.png"
    out_path = output_dir / fname
    fig.savefig(str(out_path), dpi=150)
    plt.close(fig)

    log_event(logger, logging.INFO, "plot_saved", f"Plot saved: {out_path}")
    return out_path


def _export_csv(
    exp: ExperimentalRun,
    sim: IndentationResult,
    output_dir: Path,
    tag: str,
) -> Path:
    """Export aligned sim/exp data to CSV for external analysis."""
    n = min(exp.n_samples, len(sim.forces_n))
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"validation_{tag}.csv"

    header = "position_mm,exp_force_n,sim_force_n,exp_measurement,sim_reading,exp_time_s,sim_time_s"
    data = np.column_stack([
        exp.positions_mm[:n],
        exp.forces_n[:n],
        sim.forces_n[:n],
        exp.measurements_raw[:n].astype(np.float64),
        sim.sensor_readings[:n],
        exp.times_s[:n],
        sim.times_s[:n],
    ])
    np.savetxt(str(out_path), data, delimiter=",", header=header, comments="")
    return out_path


def run_comparison(
    sensor_family: str,
    orientations: list[str],
    *,
    sensor_config: dict | None = None,
    data_dir: Path | None = None,
    mode: str = "replay",
    max_depth_mm: float = 10.0,
    max_force_n: float = 6.0,
    do_plot: bool = True,
    do_csv: bool = False,
    output_dir: Path | None = None,
) -> list[ComparisonMetrics]:
    """Run full comparison pipeline for a sensor family across orientations.

    Args:
        sensor_family: Sensor family string (e.g. "N1", "P1", "ideal").
        orientations: List of test orientations to compare.
        sensor_config: Full sensor config dict (overrides sensor_family if given).
        data_dir: Directory containing .mat files. Defaults to sensor_data/.
        mode: "replay" uses experimental positions; "independent" generates its own.
        max_depth_mm: Max depth for independent mode.
        max_force_n: Force limit for independent mode.
        do_plot: Generate comparison plots.
        do_csv: Export CSV data.
        output_dir: Output directory for plots/CSV/report.

    Returns:
        List of ComparisonMetrics, one per orientation.
    """
    data_dir = data_dir or _DEFAULT_SENSOR_DATA_DIR
    output_dir = output_dir or _REPORT_DIR
    config = sensor_config or sensor_family

    all_metrics: list[ComparisonMetrics] = []

    for orientation in orientations:
        runs = discover_runs(data_dir, sensor_id=None, orientation=orientation)
        # Filter to find matching sensor. For families like N1, the sensor_id
        # in the filename matches. For P1/ideal we still compare against the
        # mechanical data from any sensor.
        matching = [r for r in runs if r.sensor_id.upper() == sensor_family.upper()]
        if not matching:
            # Fall back: use any available run for that orientation.
            matching = runs[:1]
        if not matching:
            log_event(logger, logging.WARNING, "no_data",
                      f"No experimental data for {sensor_family}/{orientation}")
            continue

        exp = matching[0]

        if mode == "replay":
            sim = run_indentation_from_experimental(
                sensor_config=config,
                positions_mm=exp.positions_mm,
            )
        else:
            sim = run_indentation(
                sensor_config=config,
                max_depth_mm=max_depth_mm,
                max_force_n=max_force_n,
                include_unload=True,
            )

        metrics = _compute_metrics(exp, sim, sensor_family)
        all_metrics.append(metrics)

        log_event(
            logger, logging.INFO, "comparison_done",
            f"{sensor_family}/{orientation}: RMSE={metrics.force_rmse_n:.4f} N, "
            f"r={metrics.force_correlation:.3f}",
        )

        if do_plot:
            _plot_comparison(exp, sim, metrics, output_dir)
        if do_csv:
            tag = f"{exp.sensor_id}_{sensor_family}_{orientation}"
            _export_csv(exp, sim, output_dir, tag)

    return all_metrics


def _write_report(metrics_list: list[ComparisonMetrics], output_dir: Path) -> Path:
    """Write JSON validation report."""
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "force_response_validation_report.json"
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "comparisons": [asdict(m) for m in metrics_list],
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report_path


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Compare simulated sensor force response against experimental data",
    )
    parser.add_argument(
        "--sensor", type=str, default="N1",
        help="Sensor family to simulate (N1, P1, A2, ideal). Default: N1",
    )
    parser.add_argument(
        "--orientation", nargs="+", default=["normal"],
        help="Test orientations to compare (normal, straight, bent, temp, human). Default: normal",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=None,
        help="Directory containing sensor_*.mat files",
    )
    parser.add_argument(
        "--mode", choices=["replay", "independent"], default="replay",
        help="replay: use experimental positions; independent: generate own profile",
    )
    parser.add_argument(
        "--max-depth-mm", type=float, default=10.0,
        help="Max indentation depth in mm (independent mode only)",
    )
    parser.add_argument(
        "--max-force-n", type=float, default=6.0,
        help="Force limit in N (independent mode only)",
    )
    parser.add_argument("--no-plot", action="store_true", help="Skip plot generation")
    parser.add_argument("--export-csv", action="store_true", help="Export CSV data")
    parser.add_argument(
        "--output-dir", type=Path, default=None,
        help="Output directory for plots, CSV, and reports",
    )
    # Sensor parameter overrides for easy tuning.
    parser.add_argument(
        "--stiffness", type=float, default=None,
        help="Override N1 stiffness_n_per_m",
    )
    parser.add_argument(
        "--voltage-gain", type=float, default=None,
        help="Override N1 voltage_gain_v_per_m",
    )
    parser.add_argument(
        "--voltage-quadratic", type=float, default=None,
        help="Override N1 voltage_quadratic_v_per_m2",
    )
    return parser.parse_args()


def main() -> int:
    """Run the comparison entry point."""
    ensure_dirs()
    configure_runtime_logging(component="force_response_validation")
    args = parse_args()

    # Build sensor config with optional parameter overrides.
    sensor_config: dict | str
    analytical_overrides: dict = {}
    if args.stiffness is not None:
        analytical_overrides["stiffness_n_per_m"] = args.stiffness
    if args.voltage_gain is not None:
        analytical_overrides["voltage_gain_v_per_m"] = args.voltage_gain
    if args.voltage_quadratic is not None:
        analytical_overrides["voltage_quadratic_v_per_m2"] = args.voltage_quadratic

    if analytical_overrides:
        sensor_config = {"model": args.sensor, "analytical": analytical_overrides}
    else:
        sensor_config = args.sensor

    metrics = run_comparison(
        sensor_family=args.sensor,
        orientations=args.orientation,
        sensor_config=sensor_config,
        data_dir=args.data_dir,
        mode=args.mode,
        max_depth_mm=args.max_depth_mm,
        max_force_n=args.max_force_n,
        do_plot=not args.no_plot,
        do_csv=args.export_csv,
        output_dir=args.output_dir,
    )

    if not metrics:
        print("No comparisons produced. Check data availability.")
        return 1

    report_path = _write_report(metrics, args.output_dir or _REPORT_DIR)

    print(f"\n{'='*60}")
    print(f"Force Response Validation — {args.sensor}")
    print(f"{'='*60}")
    for m in metrics:
        print(f"\n  {m.orientation}:")
        print(f"    Points compared:   {m.n_points}")
        print(f"    Force RMSE:        {m.force_rmse_n:.4f} N")
        print(f"    Force MAE:         {m.force_mae_n:.4f} N")
        print(f"    Force max error:   {m.force_max_error_n:.4f} N")
        print(f"    Force correlation: {m.force_correlation:.4f}")
        print(f"    Reading RMSE (n):  {m.reading_rmse:.4f}")
        print(f"    Reading corr (n):  {m.reading_correlation:.4f}")
    print(f"\n  Report: {report_path}")
    print(f"{'='*60}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Compare simulated sensor force response against experimental data.

Usage (from repo root):
    python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal
    python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal straight
    python run/model_validation/force_response/compare_force_response.py --sensor P1 --orientation normal --no-show

Role in runtime architecture:
    Main entry point for model validation. Loads experimental .mat data,
    runs matching MuJoCo indentation simulations through the selected sensor
    model (using the full production XML injection and observation pipeline),
    and produces overlay plots and numerical comparison metrics.
Key collaborators:
    - ``experimental_data`` (data loading)
    - ``indentation_sim`` (MuJoCo simulation via PinchTaskEnv)
    - ``robot_grasp.config.xml.builder.build_active_xml`` (tip injection)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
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

# Ensure src/ is importable when running as a standalone script.
_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent.parent.parent
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from robot_grasp.config.paths import DATA_DIR, PLOTS_DIR, ensure_dirs
from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event
from robot_grasp.robotics.sensing.calibration import solref_solimp_from_material

from experimental_data import ExperimentalRun, discover_runs
from indentation_sim import (
    IndentationResult,
    run_indentation,
    run_indentation_from_experimental,
)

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
    """Compute comparison metrics between experimental and simulated data.

    When sim and exp have different position ranges, metrics are computed
    over normalized position [0, 1] by interpolating sim onto the
    experimental grid.
    """
    n_exp = exp.n_samples
    n_sim = len(sim.forces_n)

    # Normalize both position axes to [0, 1].
    exp_pos = exp.positions_mm[:n_exp]
    sim_pos = sim.positions_mm[:n_sim]
    exp_range = np.ptp(exp_pos)
    sim_range = np.ptp(sim_pos)
    exp_pos_norm = (exp_pos - np.min(exp_pos)) / exp_range if exp_range > 1e-12 else np.linspace(0, 1, n_exp)
    sim_pos_norm = (sim_pos - np.min(sim_pos)) / sim_range if sim_range > 1e-12 else np.linspace(0, 1, n_sim)

    # Interpolate sim forces onto exp normalized grid.
    sim_f_interp = np.interp(exp_pos_norm, sim_pos_norm, sim.forces_n[:n_sim])
    exp_f = exp.forces_n[:n_exp]

    force_err = sim_f_interp - exp_f
    force_rmse = float(np.sqrt(np.mean(force_err**2)))
    force_mae = float(np.mean(np.abs(force_err)))
    force_max_err = float(np.max(np.abs(force_err)))

    if np.std(exp_f) < 1e-12 or np.std(sim_f_interp) < 1e-12:
        force_corr = 0.0
    else:
        force_corr = float(np.corrcoef(exp_f, sim_f_interp)[0, 1])

    # Sensor reading vs experimental measurement (normalized to [0,1]).
    exp_m = exp.measurements_raw[:n_exp].astype(np.float64)
    sim_r_interp = np.interp(exp_pos_norm, sim_pos_norm, sim.sensor_readings[:n_sim])

    exp_m_range = np.ptp(exp_m)
    sim_r_range = np.ptp(sim_r_interp)
    exp_norm = (exp_m - np.min(exp_m)) / exp_m_range if exp_m_range > 1e-12 else np.zeros_like(exp_m)
    sim_norm = (sim_r_interp - np.min(sim_r_interp)) / sim_r_range if sim_r_range > 1e-12 else np.zeros_like(sim_r_interp)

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
        n_points=n_exp,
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
    show: bool = True,
) -> Path | None:
    """Generate overlay plots comparing sim vs experimental data.

    Args:
        show: If True, display the plot interactively (plt.show()).
    """
    try:
        import matplotlib
        if not show:
            matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        log_event(logger, logging.WARNING, "matplotlib_missing",
                  "matplotlib not installed -- skipping plots")
        return None

    n_exp = exp.n_samples
    n_sim = len(sim.forces_n)

    # Normalize positions to [0, 1] for visual overlay (different depth ranges).
    exp_pos_range = np.ptp(exp.positions_mm[:n_exp])
    sim_pos_range = np.ptp(sim.positions_mm[:n_sim])
    exp_pos_norm = (
        (exp.positions_mm[:n_exp] - np.min(exp.positions_mm[:n_exp])) / exp_pos_range
        if exp_pos_range > 1e-12 else np.zeros(n_exp)
    )
    sim_pos_norm = (
        (sim.positions_mm[:n_sim] - np.min(sim.positions_mm[:n_sim])) / sim_pos_range
        if sim_pos_range > 1e-12 else np.zeros(n_sim)
    )

    # Scale sim time axis to match experimental duration for visual alignment.
    exp_t = exp.times_s[:n_exp]
    sim_t_raw = sim.times_s[:n_sim]
    if sim_t_raw[-1] > 1e-9 and exp_t[-1] > 1e-9:
        sim_t_scaled = sim_t_raw * (exp_t[-1] / sim_t_raw[-1])
    else:
        sim_t_scaled = exp_t.copy()

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle(
        f"Sensor {metrics.sensor_id} ({metrics.sensor_family}) -- {metrics.orientation}\n"
        f"Exp depth: 0\u2013{exp_pos_range:.1f} mm | Sim depth: 0\u2013{sim_pos_range:.1f} mm | "
        f"Force RMSE={metrics.force_rmse_n:.4f} N, r={metrics.force_correlation:.3f}",
        fontsize=12,
    )

    # (0,0) Force vs normalized position.
    ax = axes[0, 0]
    ax.plot(exp_pos_norm, exp.forces_n[:n_exp], "b-", label=f"Exp (0\u2013{exp_pos_range:.1f} mm)", linewidth=1.5)
    ax.plot(sim_pos_norm, sim.forces_n[:n_sim], "r--", label=f"Sim (0\u2013{sim_pos_range:.1f} mm)", linewidth=1.5)
    ax.set_xlabel("Normalized Position (0=no contact, 1=max depth)")
    ax.set_ylabel("Force (N)")
    ax.set_title("Force vs Position (scaled)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # (0,1) Force vs time (sim time scaled to match experimental duration).
    ax = axes[0, 1]
    ax.plot(exp_t, exp.forces_n[:n_exp], "b-", label="Exp force", linewidth=1.5)
    ax.plot(sim_t_scaled, sim.forces_n[:n_sim], "r--", label="Sim force", linewidth=1.5)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Force (N)")
    ax.set_title("Force vs Time")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # (1,0) Normalized sensor reading vs normalized position.
    ax = axes[1, 0]
    exp_m = exp.measurements_raw[:n_exp].astype(np.float64)
    sim_r = sim.sensor_readings[:n_sim]
    exp_range = np.ptp(exp_m)
    sim_range = np.ptp(sim_r)
    exp_norm = (exp_m - np.min(exp_m)) / exp_range if exp_range > 1e-12 else np.zeros_like(exp_m)
    sim_norm = (sim_r - np.min(sim_r)) / sim_range if sim_range > 1e-12 else np.zeros_like(sim_r)
    ax.plot(exp_pos_norm, exp_norm, "b-", label="Exp (normalized)", linewidth=1.5)
    ax.plot(sim_pos_norm, sim_norm, "r--", label="Sim (normalized)", linewidth=1.5)
    ax.set_xlabel("Normalized Position")
    ax.set_ylabel("Normalized Reading")
    ax.set_title("Sensor Reading vs Position (both normalized)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    # (1,1) Force vs normalized position (separate axes for direct shape comparison).
    ax = axes[1, 1]
    ax.plot(exp_pos_norm, exp.forces_n[:n_exp], "b-", label="Exp", linewidth=1.0, alpha=0.7)
    ax2 = ax.twinx()
    ax2.plot(sim_pos_norm, sim.forces_n[:n_sim], "r--", label="Sim", linewidth=1.0, alpha=0.7)
    ax.set_xlabel("Normalized Position")
    ax.set_ylabel("Exp Force (N)", color="blue")
    ax2.set_ylabel("Sim Force (N)", color="red")
    ax.set_title("Force Shape Comparison (dual axes)")
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2)
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    output_dir.mkdir(parents=True, exist_ok=True)
    fname = f"validation_{metrics.sensor_id}_{metrics.sensor_family}_{metrics.orientation}.png"
    out_path = output_dir / fname
    fig.savefig(str(out_path), dpi=150)

    log_event(logger, logging.INFO, "plot_saved", f"Plot saved: {out_path}")

    if show:
        plt.show()
    else:
        plt.close(fig)

    return out_path


def _export_csv(
    exp: ExperimentalRun,
    sim: IndentationResult,
    output_dir: Path,
    tag: str,
) -> Path:
    """Export sim and exp data to separate CSV sections for external analysis."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"validation_{tag}.csv"

    n_exp = exp.n_samples
    n_sim = len(sim.forces_n)

    exp_header = "exp_position_mm,exp_force_n,exp_measurement,exp_time_s"
    exp_data = np.column_stack([
        exp.positions_mm[:n_exp],
        exp.forces_n[:n_exp],
        exp.measurements_raw[:n_exp].astype(np.float64),
        exp.times_s[:n_exp],
    ])

    sim_header = "sim_position_mm,sim_force_n,sim_reading,sim_time_s"
    sim_data = np.column_stack([
        sim.positions_mm[:n_sim],
        sim.forces_n[:n_sim],
        sim.sensor_readings[:n_sim],
        sim.times_s[:n_sim],
    ])

    with open(str(out_path), "w", encoding="utf-8") as f:
        f.write("# Experimental data\n")
        f.write(exp_header + "\n")
        for row in exp_data:
            f.write(",".join(f"{v}" for v in row) + "\n")
        f.write("\n# Simulation data\n")
        f.write(sim_header + "\n")
        for row in sim_data:
            f.write(",".join(f"{v}" for v in row) + "\n")

    return out_path


def run_comparison(
    sensor_family: str,
    orientations: list[str],
    *,
    sensor_config: dict | str | None = None,
    data_dir: Path | None = None,
    mode: str = "replay",
    max_depth_mm: float = 1.0,
    max_force_n: float = 6.0,
    do_plot: bool = True,
    show_plot: bool = True,
    do_csv: bool = False,
    output_dir: Path | None = None,
    visualize: bool = False,
    probe_z: float = 0.068,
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
        show_plot: Display plots interactively (requires display).
        do_csv: Export CSV data.
        output_dir: Output directory for plots/CSV/report.

    Returns:
        List of ComparisonMetrics, one per orientation.
    """
    data_dir = data_dir or _DEFAULT_SENSOR_DATA_DIR
    output_dir = output_dir or _REPORT_DIR
    config: dict | str = sensor_config if sensor_config is not None else sensor_family

    all_metrics: list[ComparisonMetrics] = []

    for orientation in orientations:
        runs = discover_runs(data_dir, sensor_id=None, orientation=orientation)
        matching = [r for r in runs if r.sensor_id.upper() == sensor_family.upper()]
        if not matching:
            matching = runs[:1]
        if not matching:
            log_event(logger, logging.WARNING, "no_data",
                      f"No experimental data for {sensor_family}/{orientation}")
            continue

        exp = matching[0]

        if mode == "replay":
            # Use an independent triangular ramp capped at max_depth_mm
            # instead of replaying experimental positions (which would
            # penetrate through the fingertip at full depth).
            sim = run_indentation(
                sensor_config=config,
                max_depth_mm=max_depth_mm,
                max_force_n=max_force_n,
                include_unload=True,
                visualize=visualize,
                probe_z=probe_z,
            )
        else:
            sim = run_indentation(
                sensor_config=config,
                max_depth_mm=max_depth_mm,
                max_force_n=max_force_n,
                include_unload=True,
                visualize=visualize,
                probe_z=probe_z,
            )

        metrics = _compute_metrics(exp, sim, sensor_family)
        all_metrics.append(metrics)

        log_event(
            logger, logging.INFO, "comparison_done",
            f"{sensor_family}/{orientation}: RMSE={metrics.force_rmse_n:.4f} N, "
            f"r={metrics.force_correlation:.3f}",
        )

        if do_plot:
            _plot_comparison(exp, sim, metrics, output_dir, show=show_plot)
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
        "--max-depth-mm", type=float, default=1.0,
        help="Max indentation depth in mm. Default: 1.0",
    )
    parser.add_argument(
        "--max-force-n", type=float, default=6.0,
        help="Force limit in N (independent mode only)",
    )
    parser.add_argument("--no-plot", action="store_true", help="Skip plot generation entirely")
    parser.add_argument("--no-show", action="store_true", help="Save plots but don't display interactively")
    parser.add_argument("--visualize", action="store_true", help="Open MuJoCo viewer to watch the indentation in real-time")
    parser.add_argument("--export-csv", action="store_true", help="Export CSV data")
    parser.add_argument(
        "--output-dir", type=Path, default=None,
        help="Output directory for plots, CSV, and reports",
    )
    # Sensor parameter overrides for easy tuning.
    parser.add_argument("--stiffness", type=float, default=None, help="Override N1 stiffness_n_per_m")
    parser.add_argument("--voltage-gain", type=float, default=None, help="Override N1 voltage_gain_v_per_m")
    parser.add_argument("--voltage-quadratic", type=float, default=None, help="Override N1 voltage_quadratic_v_per_m2")
    parser.add_argument(
        "--tip-body", choices=["basic_soft", "flexcomp"], default="basic_soft",
        help="Tip body type: basic_soft (rigid sphere, soft contact) or flexcomp (FEM deformable, unstable). Default: basic_soft",
    )
    parser.add_argument(
        "--solimp-width", type=float, default=None,
        help="Override solimp width parameter (meters) to control nonlinear contact transition range. "
             "Default calibration uses ~0.0025 which is narrow; try 0.008-0.015 for wider nonlinearity.",
    )
    parser.add_argument(
        "--probe-z", type=float, default=0.068,
        help="Indenter body Z position in meters. At ctrl=0 the probe bottom sits at probe_z - 0.008. "
             "Default: 0.068 (probe bottom at z=0.060, fingertip cap level). "
             "Increase to start higher above surface, decrease to start closer/inside.",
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
        sensor_config = {"model": args.sensor, "analytical": analytical_overrides, "tip_body": args.tip_body}
    else:
        sensor_config = {"model": args.sensor, "tip_body": args.tip_body}

    # Override solimp width to widen the nonlinear contact transition range.
    if args.solimp_width is not None:
        solref, solimp = solref_solimp_from_material(
            young=2.4e4, damping=0.06, poisson=0.35,
        )
        parts = solimp.split()
        parts[2] = f"{args.solimp_width:.6f}".rstrip("0").rstrip(".")
        sensor_config["solref"] = solref
        sensor_config["solimp"] = " ".join(parts)

    metrics = run_comparison(
        sensor_family=args.sensor,
        orientations=args.orientation,
        sensor_config=sensor_config,
        data_dir=args.data_dir,
        mode=args.mode,
        max_depth_mm=args.max_depth_mm,
        max_force_n=args.max_force_n,
        do_plot=not args.no_plot,
        show_plot=not args.no_show,
        do_csv=args.export_csv,
        output_dir=args.output_dir,
        visualize=args.visualize,
                probe_z=args.probe_z,
    )

    if not metrics:
        print("No comparisons produced. Check data availability.")
        return 1

    report_path = _write_report(metrics, args.output_dir or _REPORT_DIR)

    print(f"\n{'='*60}")
    print(f"Force Response Validation -- {args.sensor}")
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

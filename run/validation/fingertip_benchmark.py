"""Cross-fingertip benchmarking entrypoint for realistic sensor-model comparison."""

from __future__ import annotations

import argparse

from robot_grasp.config.system.paths import DATA_DIR, PLOTS_DIR
from robot_grasp.plotting.sensor_validation import plot_fingertip_benchmark
from robot_grasp.robotics.sensing.benchmarking import (
    discover_fingertip_families,
    run_fingertip_benchmark,
    write_benchmark_csv,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark and rank fingertip sensor simulations.")
    parser.add_argument(
        "--families",
        nargs="*",
        default=None,
        help="Optional fingertip families to benchmark (example: N1 G1 A2).",
    )
    parser.add_argument(
        "--channel",
        type=int,
        default=0,
        help="Sensor channel index used for modeled-data families.",
    )
    parser.add_argument(
        "--with-noise",
        action="store_true",
        help="Enable noise model during benchmark traces.",
    )
    parser.add_argument(
        "--without-deformation",
        action="store_true",
        help="Disable deformation model to inspect idealized transfer behavior.",
    )
    parser.add_argument(
        "--sample-count",
        type=int,
        default=180,
        help="Samples per loading/unloading half-cycle.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    families = [str(f).upper() for f in args.families] if args.families else discover_fingertip_families(DATA_DIR)
    if not families:
        raise RuntimeError("No fingertip families found to benchmark.")

    print(f"Running benchmark for {len(families)} families: {', '.join(families)}")

    results, traces = run_fingertip_benchmark(
        data_dir=DATA_DIR,
        families=families,
        channel=max(0, int(args.channel)),
        include_noise=bool(args.with_noise),
        include_deformation=not bool(args.without_deformation),
        saturate_limits=True,
        sample_count=max(30, int(args.sample_count)),
        dt_s=0.01,
    )

    if not results:
        raise RuntimeError("Benchmark did not produce results. Verify that sensor data files are available.")

    csv_path = PLOTS_DIR / "benchmarks" / "fingertip_benchmark_summary.csv"
    html_path = PLOTS_DIR / "benchmarks" / "fingertip_benchmark_dashboard.html"

    write_benchmark_csv(results, csv_path)
    plot_fingertip_benchmark(results, traces, str(html_path))

    print("\nTop fingertip candidates:")
    for idx, result in enumerate(results[:8], start=1):
        print(
            f"{idx:>2}. {result.family:<3} | score={result.quality_score:.3f} | "
            f"sens={result.force_sensitivity_adc_per_n:.2f} ADC/N | "
            f"rmse={result.force_inference_rmse_n:.3f} N | multimodal={result.multimodal_index:.3f}"
        )

    print(f"\nCSV summary: {csv_path}")
    print(f"Interactive dashboard: {html_path}")


if __name__ == "__main__":
    main()

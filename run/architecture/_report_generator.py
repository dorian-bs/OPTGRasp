"""Generate markdown performance report from JSON profiling results.

Usage:
    python run/architecture/_report_generator.py --input results.json [--output report.md]

Role in runtime architecture:
    Transforms JSON profiling output into a structured, human-readable
    markdown report with embedded chart references and auto-generated
    improvement recommendations.
Key collaborators:
    - profile_unified.py (produces the JSON input)
    - _charts.py (produces the PNG chart files)
Invariants and safety constraints:
    - Pure function of input data; no side effects beyond file writes.
    - Can be run standalone to regenerate reports from saved JSON.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path


def _fmt(val, fmt=".2f"):
    try:
        return f"{float(val):{fmt}}"
    except (TypeError, ValueError):
        return str(val)


def _section_header(title: str, level: int = 2) -> str:
    return f"\n{'#' * level} {title}\n"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join("---" for _ in headers) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _generate_recommendations(results: dict) -> list[str]:
    """Auto-generate recommendations from profiling data."""
    recs: list[str] = []

    # Stage share analysis
    headless_agg = results.get("headless", {}).get("aggregate", {})
    stage_share = headless_agg.get("stage_share_pct", {})

    observe_pct = float(stage_share.get("observe", 0.0))
    if observe_pct > 10.0:
        recs.append(
            f"**Sensor observe stage** consumes {observe_pct:.1f}% of loop time. "
            f"Consider using a lighter sensor model (ideal) for optimization, "
            f"or cache intermediate sensor computations."
        )

    render_pct = float(stage_share.get("render", 0.0))
    if render_pct > 15.0:
        recs.append(
            f"**Rendering** consumes {render_pct:.1f}% of loop time. "
            f"Use headless mode (headless_no_render=True) during optimization."
        )

    telemetry_pct = float(stage_share.get("telemetry_publish", 0.0))
    if telemetry_pct > 8.0:
        recs.append(
            f"**Telemetry publication** consumes {telemetry_pct:.1f}% of loop time. "
            f"Consider debouncing or reducing publication frequency."
        )

    env_step_pct = float(stage_share.get("env_step", 0.0))
    if env_step_pct > 30.0:
        recs.append(
            f"**MuJoCo env_step** dominates at {env_step_pct:.1f}%. "
            f"This is expected for physics-heavy workloads. Consider reducing "
            f"simulation substeps or contact complexity."
        )

    ctrl_pct = float(stage_share.get("controller_advance", 0.0))
    if ctrl_pct > 15.0:
        recs.append(
            f"**Controller advance** consumes {ctrl_pct:.1f}%. "
            f"If using MPC, reduce horizon length or switch to PID for optimization speed."
        )

    # Speed scaling
    scaling = results.get("speed_scaling", [])
    if scaling:
        last = scaling[-1]
        eff = float(last.get("avg_speed_efficiency", 0.0))
        if eff < 0.6:
            recs.append(
                f"Speed efficiency at max scale is only {eff:.1%}. "
                f"The runtime is CPU-bound. Reduce speed scale or use a lighter fidelity profile."
            )

    # Memory
    mem = results.get("memory", {})
    if mem:
        delta = float(mem.get("rss_delta_mb", 0.0))
        gc_freq = float(mem.get("gc_frequency_per_s", 0.0))
        if delta > 50.0:
            recs.append(
                f"**Memory growth** of {delta:.1f} MB detected during profiling. "
                f"Investigate potential memory leaks in the physics loop."
            )
        if gc_freq > 10.0:
            recs.append(
                f"**High GC pressure** ({gc_freq:.1f} collections/s). "
                f"Reduce allocations in the hot loop to minimize jitter."
            )

    # UI coupling
    coupling = results.get("ui_coupling", [])
    if coupling:
        headless_var = next((c for c in coupling if c.get("headless_no_render")), None)
        mat_var = next((c for c in coupling if "materialize" in str(c.get("variant", ""))), None)
        if headless_var and mat_var:
            h_rate = float(headless_var.get("avg_loop_hz", 0.0))
            m_rate = float(mat_var.get("avg_loop_hz", 0.0))
            if h_rate > 0 and m_rate > 0:
                overhead = (1 - m_rate / h_rate) * 100
                if overhead > 10:
                    recs.append(
                        f"**UI materialization** reduces loop rate by {overhead:.1f}%. "
                        f"Consider reducing UI update frequency or batch queue draining."
                    )

    # Queue drops
    for c in coupling:
        drops = int(c.get("queue_drop_count", c.get("sample_queue_drop_count", 0)))
        if drops > 0:
            recs.append(
                f"**Sample queue drops** detected ({drops} in variant '{c.get('variant', '?')}'). "
                f"Increase queue size or reduce production rate."
            )
            break

    # Controller comparison
    ctrl = results.get("controller_comparison", {})
    overhead_factor = float(ctrl.get("overhead_factor", 0.0))
    if overhead_factor > 10.0:
        recs.append(
            f"**MPC solver overhead** is {overhead_factor:.1f}x PID. "
            f"For optimization speed, prefer PID unless MPC realism is required."
        )

    if not recs:
        recs.append("No critical bottlenecks identified. The runtime is well-balanced.")

    return recs


def generate_report(results: dict, charts_dir: Path | None = None) -> str:
    """Generate a markdown report from unified profiling results."""
    lines: list[str] = []
    meta = results.get("meta", {})

    # ── Header ────────────────────────────────────────────────────────────
    lines.append("# OPT Runtime Performance Report")
    lines.append("")
    lines.append(f"**Generated**: {meta.get('timestamp', datetime.now().isoformat())}")
    lines.append(f"**Suite**: {meta.get('suite', 'unknown')}")
    lines.append(f"**XML**: `{meta.get('xml', 'unknown')}`")
    lines.append(f"**Controller**: {meta.get('controller', 'unknown')}")
    lines.append(f"**Duration**: {meta.get('duration_s', '?')}s (warmup: {meta.get('warmup_s', '?')}s)")
    lines.append(f"**Platform**: {meta.get('platform', '?')} / Python {meta.get('python_version', '?')}")
    lines.append("")

    # ── Executive Summary ─────────────────────────────────────────────────
    lines.append(_section_header("Executive Summary"))

    headless_agg = results.get("headless", {}).get("aggregate", {})
    if headless_agg:
        loop_hz = headless_agg.get("loop_rate_hz", 0.0)
        sim_wall = headless_agg.get("sim_seconds_per_wall_second", 0.0)
        compute = headless_agg.get("compute_utilization_pct", 0.0)

        # Find top bottleneck
        shares = headless_agg.get("stage_share_pct", {})
        non_idle = {k: v for k, v in shares.items() if k not in ("sleep", "optimization_pace")}
        if non_idle:
            top_stage = max(non_idle, key=non_idle.get)
            top_share = non_idle[top_stage]
        else:
            top_stage, top_share = "unknown", 0.0

        lines.append(f"- **Throughput**: Physics loop runs at **{loop_hz:.0f} Hz** "
                      f"({sim_wall:.2f} sim-seconds per wall-second)")
        lines.append(f"- **Compute utilisation**: {compute:.1f}%")
        lines.append(f"- **Top bottleneck**: `{top_stage}` consumes {top_share:.1f}% of loop time")
        lines.append("")

    # ── Recommendations ───────────────────────────────────────────────────
    lines.append(_section_header("Actionable Recommendations"))
    recs = _generate_recommendations(results)
    for i, rec in enumerate(recs, 1):
        lines.append(f"{i}. {rec}")
    lines.append("")

    # ── Stage Breakdown ───────────────────────────────────────────────────
    if headless_agg:
        lines.append(_section_header("Stage Breakdown"))
        stage_ms = headless_agg.get("stage_means_ms", {})
        stage_std = headless_agg.get("stage_stds_ms", {})
        stage_share = headless_agg.get("stage_share_pct", {})

        headers = ["Stage", "Mean (ms)", "Stdev (ms)", "Share (%)"]
        rows = []
        for name in sorted(stage_ms.keys(), key=lambda k: -stage_ms[k]):
            rows.append([
                f"`{name}`",
                _fmt(stage_ms[name], ".3f"),
                _fmt(stage_std.get(name, 0.0), ".3f"),
                _fmt(stage_share.get(name, 0.0), ".1f"),
            ])
        lines.append(_table(headers, rows))
        if charts_dir:
            lines.append(f"\n![Stage Bar Chart]({charts_dir}/stage_bar_chart.png)")
            lines.append(f"![Stage Pie Chart]({charts_dir}/stage_pie_chart.png)")
        lines.append("")

    # ── cProfile Top Functions ────────────────────────────────────────────
    cprofile_top = results.get("cprofile_top", [])
    if cprofile_top:
        lines.append(_section_header("cProfile — Top Functions"))
        headers = ["Function", "Calls", "Own Time (s)", "Cumulative (s)"]
        rows = []
        for f in cprofile_top[:15]:
            rows.append([
                f"`{f['function']}`",
                str(f["ncalls"]),
                _fmt(f["tottime_s"], ".4f"),
                _fmt(f["cumtime_s"], ".4f"),
            ])
        lines.append(_table(headers, rows))
        if charts_dir:
            lines.append(f"\n![cProfile Top Functions]({charts_dir}/cprofile_top_functions.png)")
        lines.append("")

    # ── Speed Scaling ─────────────────────────────────────────────────────
    scaling = results.get("speed_scaling", [])
    if scaling:
        lines.append(_section_header("Speed-Scale Analysis"))
        headers = ["Scale", "Loop Hz", "Sim/Wall", "Efficiency", "CPU Util %"]
        rows = []
        for r in scaling:
            rows.append([
                f"{r.get('speed_scale', 0):.0f}x",
                _fmt(r.get("avg_loop_hz", 0), ".0f"),
                _fmt(r.get("avg_sim_seconds_per_wall_second", r.get("avg_sim_per_wall", 0)), ".2f"),
                _fmt(r.get("avg_speed_efficiency", 0), ".3f"),
                _fmt(r.get("avg_compute_utilization_pct", r.get("avg_compute_util_pct", 0)), ".1f"),
            ])
        lines.append(_table(headers, rows))
        if charts_dir:
            lines.append(f"\n![Scaling Curve]({charts_dir}/scaling_curve.png)")
        lines.append("")

    # ── CPU Diagnosis ─────────────────────────────────────────────────────
    cpu = results.get("cpu_diagnosis", [])
    if cpu:
        lines.append(_section_header("CPU Timescale Diagnosis"))
        headers = ["Scale", "Wall (s)", "CPU (s)", "Sim (s)", "CPU/Wall", "CPU Util %"]
        rows = []
        for r in cpu:
            label = r.get("label", f"{r.get('speed_scale', 0):.0f}x")
            rows.append([
                str(label),
                _fmt(r.get("wall_s", 0), ".2f"),
                _fmt(r.get("cpu_s", 0), ".2f"),
                _fmt(r.get("sim_s", 0), ".2f"),
                _fmt(r.get("cpu_per_wall", 0), ".3f"),
                _fmt(r.get("cpu_util_pct", 0), ".1f"),
            ])
        lines.append(_table(headers, rows))
        lines.append("")

    # ── UI Coupling ───────────────────────────────────────────────────────
    coupling = results.get("ui_coupling", [])
    if coupling:
        lines.append(_section_header("UI-Coupling Impact"))
        headers = ["Variant", "Sim/Wall", "Loop Hz", "Avg Backlog", "Drops", "UI Work (ms)"]
        rows = []
        for c in coupling:
            rows.append([
                c.get("variant", "?"),
                _fmt(c.get("avg_sim_seconds_per_wall_second", c.get("avg_sim_per_wall", 0)), ".2f"),
                _fmt(c.get("avg_loop_hz", 0), ".0f"),
                _fmt(c.get("avg_sample_queue_backlog", c.get("avg_queue_backlog", 0)), ".1f"),
                str(c.get("sample_queue_drop_count", c.get("queue_drop_count", 0))),
                _fmt(c.get("ui_avg_work_ms", 0), ".3f"),
            ])
        lines.append(_table(headers, rows))
        lines.append("")

    # ── Memory Profile ────────────────────────────────────────────────────
    mem = results.get("memory", {})
    if mem:
        lines.append(_section_header("Memory Profile"))
        lines.append(f"- **RSS Baseline**: {mem.get('rss_baseline_mb', 0):.1f} MB")
        lines.append(f"- **RSS Peak**: {mem.get('rss_peak_mb', 0):.1f} MB")
        lines.append(f"- **RSS Delta**: +{mem.get('rss_delta_mb', 0):.1f} MB")
        lines.append(f"- **GC Frequency**: {mem.get('gc_frequency_per_s', 0):.1f} collections/s")
        lines.append(f"- **GC Generations**: Gen0={mem.get('gc_gen0_collections', 0)}, "
                      f"Gen1={mem.get('gc_gen1_collections', 0)}, "
                      f"Gen2={mem.get('gc_gen2_collections', 0)}")
        if charts_dir:
            lines.append(f"\n![Memory Profile]({charts_dir}/memory_profile.png)")
        lines.append("")

    # ── Sensor Comparison ─────────────────────────────────────────────────
    sensor = results.get("sensor_comparison", {})
    if sensor and sensor.get("per_family"):
        lines.append(_section_header("Sensor Family Comparison"))
        headers = ["Family", "Observe (ms)", "Observe Share (%)", "Loop Hz"]
        rows = []
        for entry in sensor.get("observe_cost_ranking", []):
            rows.append([
                entry["family"],
                _fmt(entry["observe_ms"], ".3f"),
                _fmt(entry.get("observe_share_pct", 0), ".1f"),
                _fmt(entry.get("loop_rate_hz", 0), ".0f"),
            ])
        lines.append(_table(headers, rows))
        if sensor.get("families_skipped"):
            lines.append(f"\n*Skipped families*: {', '.join(sensor['families_skipped'])}")
        if charts_dir:
            lines.append(f"\n![Sensor Comparison]({charts_dir}/sensor_comparison.png)")
        lines.append("")

    # ── Controller Comparison ─────────────────────────────────────────────
    ctrl = results.get("controller_comparison", {})
    pid = ctrl.get("pid", {})
    mpc = ctrl.get("mpc", {})
    if pid and mpc:
        lines.append(_section_header("Controller Comparison"))
        headers = ["Controller", "Advance (ms)", "Share (%)", "Loop Hz"]
        rows = [
            ["PID", _fmt(pid["controller_advance_ms"], ".3f"),
             _fmt(pid["controller_advance_share_pct"], ".1f"),
             _fmt(pid["loop_rate_hz"], ".0f")],
            ["MPC", _fmt(mpc["controller_advance_ms"], ".3f"),
             _fmt(mpc["controller_advance_share_pct"], ".1f"),
             _fmt(mpc["loop_rate_hz"], ".0f")],
        ]
        lines.append(_table(headers, rows))
        lines.append(f"\n**MPC overhead factor**: {ctrl.get('overhead_factor', 0):.1f}x PID")
        lines.append(f"**Loop rate delta**: {ctrl.get('loop_rate_delta_hz', 0):.1f} Hz")
        if charts_dir:
            lines.append(f"\n![Controller Comparison]({charts_dir}/controller_comparison.png)")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    """Standalone CLI for report generation from saved JSON."""
    parser = argparse.ArgumentParser(description="Generate performance report from JSON results")
    parser.add_argument("--input", required=True, help="Path to unified_profile_results.json")
    parser.add_argument("--output", default="", help="Output markdown path (default: same dir as input)")
    parser.add_argument("--charts-dir", default="", help="Relative path for chart image references")
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    with open(input_path) as f:
        results = json.load(f)

    charts_dir = Path(args.charts_dir) if args.charts_dir else input_path.parent
    output_path = Path(args.output) if args.output else input_path.parent / "performance_report.md"

    report = generate_report(results, charts_dir=charts_dir)
    output_path.write_text(report, encoding="utf-8")
    print(f"Report written to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

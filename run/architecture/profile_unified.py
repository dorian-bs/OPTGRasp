"""Unified OPT runtime performance profiler and report generator.

Usage:
    python run/architecture/profile_unified.py [--suite SUITE] [--xml XML] [--duration SECS]

Role in runtime architecture:
    Single CLI entrypoint for all runtime performance analysis.  Dispatches
    to extracted measurement modules, generates charts and reports.
Key collaborators:
    - _measure_stages, _measure_cprofile, _measure_speed_scaling
    - _measure_ui_coupling, _measure_memory
    - _measure_sensor_comparison, _measure_controller_comparison
    - _charts, _report_generator
Invariants and safety constraints:
    - Keep behaviour deterministic for fixed inputs and fixed scenario state.
    - Preserve lock-safe SharedState access patterns.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import pstats
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path

# ── Ensure project root is importable ─────────────────────────────────────
_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPT_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))
sys.path.insert(0, str(_SCRIPT_DIR))

import numpy as np

from _profiler_utils import build_shared_state, discover_xmls, wait_for_runtime
from _measure_stages import collect_stage_timings, aggregate_stage_timings
from _measure_cprofile import (
    run_cprofile,
    run_pyinstrument,
    build_flame_lines,
    generate_flame_svg,
)
from _measure_speed_scaling import (
    profile_speed_scale,
    normalize_scale_payload,
    measure_cpu_at_scale,
)
from _measure_ui_coupling import (
    profile_ui_coupling,
    normalize_ui_payload,
    profile_with_dearpygui,
)
from _measure_memory import profile_memory
from _measure_sensor_comparison import compare_sensor_families
from _measure_controller_comparison import compare_controllers
from _charts import (
    generate_bar_chart,
    generate_pie_chart,
    generate_stacked_bar,
    generate_cprofile_chart,
    generate_comparison_chart,
    generate_scaling_curve,
    generate_memory_chart,
    generate_sensor_comparison_chart,
    generate_controller_comparison_chart,
)
from _report_generator import generate_report
from robot_grasp.config.paths import ASSETS_DIR, PLOTS_DIR, ensure_dirs
from robot_grasp.ui.runtime.physics import PhysicsThread


OUTPUT_DIR = PLOTS_DIR / "performance_profile"


# ═══════════════════════════════════════════════════════════════════════════
#  CLI
# ═══════════════════════════════════════════════════════════════════════════

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="OPT Unified Performance Profiler",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Suites (--suite):
              full          All modules (stages, cProfile, pyinstrument,
                            scaling, UI coupling, CPU, memory, sensor, controller)
              headless      Headless only (stages + cProfile + pyinstrument)
              ui            UI-coupling variants + DearPyGUI live
              scaling       Speed-scale sweep + CPU diagnosis
              quick         Stage timings + cProfile only
              memory        Memory + GC tracking only
              sensor        Sensor family comparison only
              controller    PID vs MPC comparison only
        """),
    )
    parser.add_argument("--xml", type=str, default=None)
    parser.add_argument("--controller", type=str, default="PID")
    parser.add_argument("--controller-rate-hz", type=float, default=0.0)
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--warmup", type=float, default=3.0)
    parser.add_argument("--poll-s", type=float, default=0.05)
    parser.add_argument(
        "--suite", type=str, default="full",
        choices=["full", "headless", "ui", "scaling", "quick", "memory", "sensor", "controller"],
    )
    parser.add_argument("--scales", type=str, default="1,2,4,8,12,15")
    parser.add_argument("--scale", type=float, default=15.0)
    parser.add_argument("--ui-update-hz", type=float, default=60.0)
    parser.add_argument("--cpu-headless-scale", type=float, default=15.0)
    parser.add_argument("--fidelity-profile", type=str, default="")
    parser.add_argument("--skip-cprofile", action="store_true")
    parser.add_argument("--skip-pyinstrument", action="store_true")
    parser.add_argument("--skip-dearpygui", action="store_true")
    parser.add_argument("--output-dir", type=str, default="")
    parser.add_argument("--tag", type=str, default="")
    return parser.parse_args()


# ═══════════════════════════════════════════════════════════════════════════
#  Main orchestrator
# ═══════════════════════════════════════════════════════════════════════════

def main() -> int:
    ensure_dirs()
    args = parse_args()

    xmls = discover_xmls(ASSETS_DIR)
    if not xmls:
        print("ERROR: No XML scenarios found.", file=sys.stderr)
        return 1
    xml_rel = args.xml or xmls[0]

    tag = f"_{args.tag}" if args.tag else ""
    out_dir = Path(args.output_dir) if args.output_dir else OUTPUT_DIR
    out_dir = out_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}{tag}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Maintain a "latest" symlink
    latest_link = out_dir.parent / "latest"
    try:
        if latest_link.is_symlink() or latest_link.exists():
            latest_link.unlink()
        latest_link.symlink_to(out_dir.name)
    except OSError:
        pass

    suite = args.suite
    controller = str(args.controller).upper()
    fidelity = str(args.fidelity_profile or "")

    print(f"{'=' * 60}")
    print(f"  OPT Unified Performance Profiler")
    print(f"{'=' * 60}")
    print(f"  Suite:      {suite}")
    print(f"  XML:        {xml_rel}")
    print(f"  Controller: {controller}")
    print(f"  Duration:   {args.duration}s (warmup: {args.warmup}s)")
    print(f"  Output:     {out_dir}")
    print()

    results: dict = {
        "meta": {
            "suite": suite, "xml": xml_rel, "controller": controller,
            "duration_s": args.duration, "warmup_s": args.warmup,
            "timestamp": datetime.now().isoformat(),
            "python_version": sys.version.split()[0],
            "platform": sys.platform,
        }
    }

    step = 0

    # ── Stage timings (always) ────────────────────────────────────────
    if suite not in ("memory", "sensor", "controller"):
        step += 1
        print(f"[{step}] Collecting stage-level timings...")
        snapshots = collect_stage_timings(
            xml_rel, warmup_s=args.warmup, sample_s=args.duration,
            poll_s=args.poll_s, controller_type=controller,
            fidelity_profile=fidelity, controller_rate_hz=args.controller_rate_hz,
        )
        agg = aggregate_stage_timings(snapshots)
        results["headless"] = {"snapshots": snapshots, "aggregate": agg}
        print(f"    {len(snapshots)} snapshots, loop_rate={agg.get('loop_rate_hz', 0):.0f} Hz")

        generate_bar_chart(agg, out_dir / "stage_bar_chart.png")
        generate_pie_chart(agg, out_dir / "stage_pie_chart.png")
        generate_stacked_bar(agg, out_dir / "stage_stacked_bar.png")

    # ── cProfile ──────────────────────────────────────────────────────
    top_functions: list[dict] = []
    if suite in ("full", "headless", "quick") and not args.skip_cprofile:
        step += 1
        print(f"[{step}] Running cProfile...")
        profiler = run_cprofile(
            xml_rel, duration_s=args.duration,
            controller_type=controller, speed_scale=1.0,
            fidelity_profile=fidelity,
        )
        sio = io.StringIO()
        stats = pstats.Stats(profiler, stream=sio)
        stats.sort_stats("cumulative")
        stats.print_stats(50)
        (out_dir / "cprofile_stats.txt").write_text(sio.getvalue())

        top_functions = generate_cprofile_chart(stats, out_dir / "cprofile_top_functions.png")
        results["cprofile_top"] = top_functions

        step += 1
        print(f"[{step}] Generating flame graph...")
        folded = build_flame_lines(stats)
        (out_dir / "flamegraph.svg").write_text(generate_flame_svg(folded))
        (out_dir / "flamegraph_folded.txt").write_text("\n".join(folded))

    # ── pyinstrument ──────────────────────────────────────────────────
    if suite in ("full", "headless") and not args.skip_pyinstrument:
        step += 1
        print(f"[{step}] Running pyinstrument...")
        html = run_pyinstrument(xml_rel, duration_s=args.duration)
        (out_dir / "pyinstrument_calltree.html").write_text(html)

    # ── Speed-scale sweep ─────────────────────────────────────────────
    if suite in ("full", "scaling"):
        scales = [float(t.strip()) for t in args.scales.split(",") if t.strip()]
        if scales:
            step += 1
            print(f"[{step}] Speed-scale sweep: {scales}")
            state = build_shared_state(
                xml_rel, controller_type=controller,
                fidelity_profile=fidelity,
                controller_rate_hz=args.controller_rate_hz,
            )
            thread = PhysicsThread(state)
            thread.daemon = True
            thread.start()
            wait_for_runtime(state)

            scale_results = []
            for s in scales:
                r = normalize_scale_payload(
                    profile_speed_scale(state, s, warmup_s=args.warmup,
                                        sample_s=args.duration, poll_s=args.poll_s)
                )
                scale_results.append(r)
                print(f"    scale={s:.0f}x loop_hz={r['avg_loop_hz']:.0f} "
                      f"sim/wall={r['avg_sim_seconds_per_wall_second']:.2f} "
                      f"eff={r['avg_speed_efficiency']:.3f}")

            results["speed_scaling"] = scale_results
            generate_scaling_curve(scale_results, out_dir / "scaling_curve.png")

            step += 1
            print(f"[{step}] CPU timescale diagnosis...")
            cpu_results = []
            for s in scales:
                r = measure_cpu_at_scale(state, s, warmup_s=args.warmup,
                                         measure_s=args.duration)
                cpu_results.append(r)
                print(f"    scale={s:.0f}x cpu/wall={r['cpu_per_wall']:.3f} "
                      f"cpu_util={r['cpu_util_pct']:.1f}%")

            with state.lock:
                state.headless_no_render = True
            headless_row = measure_cpu_at_scale(
                state, float(args.cpu_headless_scale),
                warmup_s=args.warmup, measure_s=args.duration,
            )
            headless_row["label"] = "headless_no_render"
            cpu_results.append(headless_row)
            print(f"    headless scale={float(args.cpu_headless_scale):.0f}x "
                  f"cpu/wall={headless_row['cpu_per_wall']:.3f} "
                  f"cpu_util={headless_row['cpu_util_pct']:.1f}%")
            results["cpu_diagnosis"] = cpu_results

            with state.lock:
                state.mode = "quit"
            thread.join(timeout=5.0)

    # ── UI coupling ───────────────────────────────────────────────────
    if suite in ("full", "ui"):
        step += 1
        print(f"[{step}] UI-coupling variants...")
        state = build_shared_state(
            xml_rel, controller_type=controller, headless=False,
            speed_scale=args.scale, fidelity_profile=fidelity,
            controller_rate_hz=args.controller_rate_hz,
        )
        thread = PhysicsThread(state)
        thread.daemon = True
        thread.start()
        wait_for_runtime(state)

        variants = [
            {"name": "physics_headless_no_render", "headless": True, "ui_mode": "none"},
            {"name": "render_no_ui_consumer", "headless": False, "ui_mode": "none"},
            {"name": "render_ui_drain_only", "headless": False, "ui_mode": "drain"},
            {"name": "render_ui_drain_and_materialize", "headless": False, "ui_mode": "materialize"},
        ]
        coupling_results = []
        for v in variants:
            r = normalize_ui_payload(
                profile_ui_coupling(
                    state, scale=args.scale, fidelity_profile=fidelity,
                    headless_no_render=v["headless"], ui_mode=v["ui_mode"],
                    ui_update_hz=args.ui_update_hz, warmup_s=args.warmup,
                    sample_s=args.duration, poll_s=args.poll_s,
                ), v["name"],
            )
            coupling_results.append(r)
            print(f"    {r['variant']}: sim/wall={r['avg_sim_seconds_per_wall_second']:.2f} "
                  f"drops={r['sample_queue_drop_count']} ui_ms={r['ui_avg_work_ms']:.3f}")

        results["ui_coupling"] = coupling_results
        mat = next((r for r in coupling_results if "materialize" in r.get("variant", "")), None)
        if mat:
            results["ui_coupling_materialize"] = {"aggregate": {
                "loop_rate_hz": mat["avg_loop_hz"],
                "sim_seconds_per_wall_second": mat["avg_sim_per_wall"],
            }}

        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)

    # ── DearPyGUI live ────────────────────────────────────────────────
    if suite in ("full", "ui") and not args.skip_dearpygui:
        step += 1
        print(f"[{step}] DearPyGUI live profiling...")
        dpg_result = profile_with_dearpygui(
            xml_rel, controller_type=controller, speed_scale=1.0,
            fidelity_profile=fidelity, warmup_s=args.warmup,
            sample_s=args.duration, poll_s=args.poll_s,
        )
        results["dearpygui_live"] = dpg_result
        dpg_agg = dpg_result.get("aggregate", {})
        print(f"    {dpg_result['snapshot_count']} snapshots, "
              f"loop_rate={dpg_agg.get('loop_rate_hz', 0):.0f} Hz")

    # ── Memory profiling ──────────────────────────────────────────────
    if suite in ("full", "memory"):
        step += 1
        print(f"[{step}] Memory + GC profiling...")
        mem_result = profile_memory(
            xml_rel, warmup_s=args.warmup, sample_s=args.duration,
            poll_s=0.1, controller_type=controller, speed_scale=1.0,
            fidelity_profile=fidelity,
        )
        results["memory"] = mem_result
        print(f"    RSS peak={mem_result['rss_peak_mb']:.1f}MB "
              f"delta={mem_result['rss_delta_mb']:.1f}MB "
              f"GC={mem_result['gc_frequency_per_s']:.1f}/s")
        generate_memory_chart(mem_result, out_dir / "memory_profile.png")

    # ── Sensor comparison ─────────────────────────────────────────────
    if suite in ("full", "sensor"):
        step += 1
        print(f"[{step}] Sensor family comparison...")
        sensor_result = compare_sensor_families(
            xml_rel, warmup_s=args.warmup, sample_s=args.duration,
            poll_s=args.poll_s, controller_type=controller,
            speed_scale=1.0, fidelity_profile=fidelity,
        )
        results["sensor_comparison"] = sensor_result
        generate_sensor_comparison_chart(sensor_result, out_dir / "sensor_comparison.png")

    # ── Controller comparison ─────────────────────────────────────────
    if suite in ("full", "controller"):
        step += 1
        print(f"[{step}] Controller comparison (PID vs MPC)...")
        ctrl_result = compare_controllers(
            xml_rel, warmup_s=args.warmup, sample_s=args.duration,
            poll_s=args.poll_s, speed_scale=1.0, fidelity_profile=fidelity,
        )
        results["controller_comparison"] = ctrl_result
        generate_controller_comparison_chart(ctrl_result, out_dir / "controller_comparison.png")

    # ── Comparison chart ──────────────────────────────────────────────
    if any(k in results for k in ("headless", "ui_coupling_materialize", "dearpygui_live")):
        generate_comparison_chart(results, out_dir / "mode_comparison.png")

    # ── Save JSON ─────────────────────────────────────────────────────
    json_path = out_dir / "unified_profile_results.json"

    def _json_default(obj):
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return str(obj)

    with open(json_path, "w") as f:
        json.dump(results, f, indent=2, default=_json_default)

    # ── Generate report ───────────────────────────────────────────────
    report_path = out_dir / "performance_report.md"
    report = generate_report(results, charts_dir=out_dir)
    report_path.write_text(report, encoding="utf-8")

    # ── Summary ───────────────────────────────────────────────────────
    print(f"\n{'=' * 60}")
    print(f"  Profiling Complete")
    print(f"{'=' * 60}")
    print(f"  Results: {json_path}")
    print(f"  Report:  {report_path}")
    print(f"  Charts:  {out_dir}")

    headless_agg = results.get("headless", {}).get("aggregate", {})
    if headless_agg:
        dpg_agg = results.get("dearpygui_live", {}).get("aggregate", {})
        mat_agg = results.get("ui_coupling_materialize", {}).get("aggregate", {})
        print(f"\n  {'Mode':<25} {'Loop Hz':>10} {'Sim/Wall':>10}")
        print(f"  {'-' * 45}")
        for label, a in [("Headless", headless_agg), ("UI Materialize", mat_agg), ("DearPyGUI Live", dpg_agg)]:
            if a:
                print(f"  {label:<25} {a.get('loop_rate_hz', 0):>10.0f} "
                      f"{a.get('sim_seconds_per_wall_second', 0):>10.2f}")

    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

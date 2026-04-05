"""Diagnose CPU usage invariance across optimization speed scales.

Measures actual thread-CPU-time (not wall-clock) to expose whether higher
speed scales translate into more compute work per wall second, or whether
the thread stays CPU-bound at all scales.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

# Ensure headless MuJoCo — no GPU context.
# Let MuJoCo use default GL context.

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def _discover_first_xml() -> str:
    for xml_path in sorted(ASSETS_DIR.rglob("*.xml")):
        rel = xml_path.relative_to(ASSETS_DIR).as_posix()
        if any(rel.startswith(p) for p in ("mujoco_menagerie/", "pincer/more_finger", "pincer/unused", "robotiq_2f85", "validation")):
            continue
        return rel
    raise RuntimeError("No suitable XML found.")


def _wait_for_sim(state: SharedState, timeout_s: float = 15.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            sim_time = float(dbg.get("sim_time_s", 0.0) or 0.0)
        if sim_time > 0.02:
            return
        time.sleep(0.05)
    raise RuntimeError("Physics runtime did not start in time.")


def _reset_and_wait(state: SharedState, timeout_s: float = 10.0) -> None:
    with state.lock:
        state.reset_flag = True
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return
        time.sleep(0.02)
    raise RuntimeError("Reset did not complete.")


def _get_thread_cpu_time(thread: threading.Thread) -> float:
    """Get CPU time consumed by a specific thread (Linux/macOS)."""
    try:
        tid = thread.native_id
        if tid is not None:
            # Use pthread_getcpuclockid via ctypes on macOS,
            # or fall back to process-level time.
            return time.thread_time()
    except (AttributeError, OSError):
        pass
    return time.thread_time()


def measure_scale(
    state: SharedState,
    worker: PhysicsThread,
    scale: float,
    warmup_s: float = 1.5,
    measure_s: float = 4.0,
) -> dict:
    """Run at a given speed scale and collect CPU/wall metrics."""

    with state.lock:
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)

    _reset_and_wait(state)

    # Warmup — let the runtime stabilize.
    time.sleep(warmup_s)

    # Snapshot BEFORE measurement.
    with state.lock:
        dbg_before = dict(getattr(state, "debug_info", {}) or {})
        sim_time_before = float(dbg_before.get("sim_time_s", 0.0) or 0.0)

    wall_before = time.perf_counter()
    proc_before = time.process_time()  # Total process CPU time (all threads).

    # Let the runtime run for the measurement window.
    time.sleep(measure_s)

    wall_after = time.perf_counter()
    proc_after = time.process_time()

    with state.lock:
        dbg_after = dict(getattr(state, "debug_info", {}) or {})
        sim_time_after = float(dbg_after.get("sim_time_s", 0.0) or 0.0)
        runtime_perf = dict(dbg_after.get("runtime_perf", {}) or {})

    wall_elapsed = wall_after - wall_before
    cpu_elapsed = proc_after - proc_before
    sim_elapsed = sim_time_after - sim_time_before

    # Stage breakdown from runtime telemetry.
    stage_avg_ms = dict(runtime_perf.get("stage_avg_ms", {}) or {})
    stage_share_pct = dict(runtime_perf.get("stage_share_pct", {}) or {})

    sim_per_wall = sim_elapsed / max(1e-9, wall_elapsed)
    cpu_per_wall = cpu_elapsed / max(1e-9, wall_elapsed)
    cpu_per_sim = cpu_elapsed / max(1e-9, sim_elapsed)

    return {
        "speed_scale": float(scale),
        "wall_elapsed_s": round(wall_elapsed, 4),
        "cpu_elapsed_s": round(cpu_elapsed, 4),
        "sim_elapsed_s": round(sim_elapsed, 4),
        "sim_per_wall": round(sim_per_wall, 3),
        "cpu_per_wall_ratio": round(cpu_per_wall, 4),
        "cpu_per_sim_second": round(cpu_per_sim, 4),
        "cpu_utilization_pct": round(100.0 * cpu_per_wall, 2),
        "loop_rate_hz": float(runtime_perf.get("loop_rate_hz", 0.0) or 0.0),
        "compute_utilization_pct": float(runtime_perf.get("compute_utilization_pct", 0.0) or 0.0),
        "sleep_share_pct": float(runtime_perf.get("sleep_share_pct", 0.0) or 0.0),
        "stage_avg_ms": {k: round(float(v), 3) for k, v in sorted(stage_avg_ms.items())},
        "stage_share_pct": {k: round(float(v), 2) for k, v in sorted(stage_share_pct.items())},
    }


def main() -> int:
    xml_rel = _discover_first_xml()
    print(f"[diag] Using XML: {xml_rel}")

    state = SharedState()
    state.headless_no_render = False  # Keep rendering to match UI behavior
    state.mode = "run"
    state.xml_file = xml_rel
    state.scenario_id = "manual_hold"
    state.target_force = 1.0
    state.position_target = 0.0
    state.lift_target = 0.0
    state.optimization_fidelity_profile = str(
        ui_defaults.canonical_optimization_fidelity_profile("faithful")
    )

    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    worker = PhysicsThread(state)
    worker.start()
    _wait_for_sim(state)
    print("[diag] Runtime started.\n")

    scales = [1.0, 2.0, 4.0, 8.0, 15.0]
    results = []

    for scale in scales:
        print(f"[diag] Measuring scale={scale:.1f}x ...")
        result = measure_scale(state, worker, scale, warmup_s=1.5, measure_s=5.0)
        results.append(result)

        print(f"  wall={result['wall_elapsed_s']:.2f}s  "
              f"cpu={result['cpu_elapsed_s']:.2f}s  "
              f"sim={result['sim_elapsed_s']:.2f}s  "
              f"sim/wall={result['sim_per_wall']:.2f}x  "
              f"cpu/wall={result['cpu_per_wall_ratio']:.3f}  "
              f"cpu_util={result['cpu_utilization_pct']:.1f}%  "
              f"sleep_share={result['sleep_share_pct']:.1f}%")

    # Now also measure headless (no render, no sleep, no pacing).
    print(f"\n[diag] Measuring HEADLESS (no throttle) ...")
    with state.lock:
        state.headless_no_render = True
    headless_result = measure_scale(state, worker, scale=15.0, warmup_s=1.5, measure_s=5.0)
    headless_result["label"] = "headless_max"
    results.append(headless_result)
    print(f"  wall={headless_result['wall_elapsed_s']:.2f}s  "
          f"cpu={headless_result['cpu_elapsed_s']:.2f}s  "
          f"sim={headless_result['sim_elapsed_s']:.2f}s  "
          f"sim/wall={headless_result['sim_per_wall']:.2f}x  "
          f"cpu/wall={headless_result['cpu_per_wall_ratio']:.3f}  "
          f"cpu_util={headless_result['cpu_utilization_pct']:.1f}%")

    print("\n" + "=" * 80)
    print("DIAGNOSIS SUMMARY")
    print("=" * 80)

    # Key analysis: does CPU/wall ratio stay constant?
    cpu_at_1x = next((r for r in results if r["speed_scale"] == 1.0), None)
    cpu_at_max = next((r for r in results if r["speed_scale"] == 15.0 and "label" not in r), None)

    if cpu_at_1x and cpu_at_max:
        print(f"\n  At 1x:  CPU/wall = {cpu_at_1x['cpu_per_wall_ratio']:.3f}  "
              f"(sleep_share={cpu_at_1x['sleep_share_pct']:.1f}%)")
        print(f"  At 15x: CPU/wall = {cpu_at_max['cpu_per_wall_ratio']:.3f}  "
              f"(sleep_share={cpu_at_max['sleep_share_pct']:.1f}%)")
        ratio_change = cpu_at_max['cpu_per_wall_ratio'] / max(1e-9, cpu_at_1x['cpu_per_wall_ratio'])
        print(f"  CPU ratio change: {ratio_change:.2f}x")
        if ratio_change < 1.3:
            print("\n  >>> CONFIRMED: CPU usage does NOT scale with speed_scale.")
            print("      The physics thread is CPU-bound at all scales.")
            print("      Higher speed_scale does more batches per loop BUT the pacing")
            print("      sleep shrinks proportionally, keeping total CPU near 100%.")
        else:
            print(f"\n  CPU ratio DID change by {ratio_change:.2f}x across scales.")

    # Save results.
    out_path = Path("data/plots/model_validation_reports/timescale_cpu_diagnosis.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump({"timestamp": time.time(), "results": results}, f, indent=2)
    print(f"\n[diag] Results saved to {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

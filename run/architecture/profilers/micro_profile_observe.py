"""Micro-profiler for the observe pipeline hot path.

Instruments each sub-operation inside _collect_force_observation_bundle and its
callees to pinpoint where wall time is spent.  Runs a single headless worker
with monkey-patched timing wrappers so production code is unchanged.

Role in runtime architecture:
    Diagnostic tool for iterative optimisation of the observation stage.
Key collaborators:
    - _profiler_utils (build_shared_state, wait_for_runtime, safe_mean)
    - PhysicsThread, PinchTaskEnv, sensor mixin, ContactAnalyzer
Invariants and safety constraints:
    - Read-only profiling; no production code modifications.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

_SCRIPT_DIR = Path(__file__).resolve().parent
_ARCH_DIR = _SCRIPT_DIR.parent
_ROOT_DIR = _ARCH_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))
sys.path.insert(0, str(_ARCH_DIR / "_internal"))

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SPEED_SCALE = 22.0
SCENARIO = "interaction_stress_long"
WARMUP_S = 4.0
SAMPLE_S = 8.0
CONTROLLER = "PID"
RATE_HZ = 50.0

# Category mapping for each operation
CATEGORIES = {
    "collect_force_observation_bundle": "total",
    "get_observations": "env_obs",
    "build_contact_context": "contact",
    "scan_contact_metrics_for_site": "contact",
    "get_step_contact_index": "contact",
    "sensor_read": "sensor_model",
    "sensor_signal_vector": "sensor_model",
    "get_kinematic_observations": "env_obs",
    "compute_force_observation": "total",
    "apply_sensor_measurement_noise": "noise_filter",
    "tactile_force_from_adc": "sensor_model",
    "stabilize_smart_force": "noise_filter",
    "aggregate_tactile_force": "noise_filter",
}

# ---------------------------------------------------------------------------
# Monkey-patch helpers
# ---------------------------------------------------------------------------

def _wrap_method(obj, method_name, timings, op_name):
    """Replace obj.method_name with a timing wrapper."""
    original = getattr(obj, method_name)

    def timed(*args, **kwargs):
        t0 = time.perf_counter()
        result = original(*args, **kwargs)
        timings[op_name].append(time.perf_counter() - t0)
        return result

    timed.__wrapped__ = original
    timed.__name__ = method_name
    setattr(obj, method_name, timed)


def _wrap_sensor_processors(env, timings):
    """Wrap .read() and .signal_vector() on each sensor processor."""
    for name, proc in env.sensor_processors.items():
        if hasattr(proc, "read"):
            _wrap_method(proc, "read", timings, "sensor_read")
        if hasattr(proc, "signal_vector"):
            _wrap_method(proc, "signal_vector", timings, "sensor_signal_vector")
        if hasattr(proc, "infer_force"):
            _wrap_method(proc, "infer_force", timings, "tactile_force_from_adc")


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def _stats(values):
    """Compute mean, std, p95 for a list of float values."""
    if not values:
        return 0.0, 0.0, 0.0
    arr = np.array(values, dtype=np.float64)
    return float(np.mean(arr)), float(np.std(arr)), float(np.percentile(arr, 95))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    from robot_grasp.ui.runtime.physics.thread import PhysicsThread
    from robot_grasp.config.paths import ASSETS_DIR
    from _profiler_utils import build_shared_state, wait_for_runtime

    # ---- Discover XML ----
    xmls_dir = ASSETS_DIR
    xml_candidates = sorted(xmls_dir.glob("pincer/two_finger/*.xml"))
    if not xml_candidates:
        print("ERROR: No XML found", file=sys.stderr)
        return 1
    xml_rel = xml_candidates[0].relative_to(xmls_dir).as_posix()

    print("=" * 70)
    print("  OBSERVE PIPELINE MICRO-PROFILER")
    print("=" * 70)
    print(f"  XML:        {xml_rel}")
    print(f"  Scenario:   {SCENARIO}")
    print(f"  Controller: {CONTROLLER}@{RATE_HZ:.0f}Hz")
    print(f"  Speed:      {SPEED_SCALE}x")
    print(f"  Warmup:     {WARMUP_S}s  Sample: {SAMPLE_S}s")
    print("-" * 70)

    # ---- Build state and start thread ----
    state = build_shared_state(
        xml_rel,
        controller_type=CONTROLLER,
        headless=True,
        speed_scale=SPEED_SCALE,
        controller_rate_hz=RATE_HZ,
    )
    with state.lock:
        state.scenario_id = SCENARIO

    thread = PhysicsThread(state)
    thread.daemon = True
    thread.start()

    try:
        wait_for_runtime(state, timeout_s=30.0)
        print("  Runtime ready. Warming up...")
        time.sleep(WARMUP_S)

        # ---- Patch phase ----
        timings: dict[str, list[float]] = defaultdict(list)
        env = thread.env

        # Bundle-level (on thread instance via bound methods)
        _wrap_method(thread, "_collect_force_observation_bundle", timings, "collect_force_observation_bundle")
        _wrap_method(thread, "_compute_force_observation", timings, "compute_force_observation")
        _wrap_method(thread, "_apply_sensor_measurement_noise", timings, "apply_sensor_measurement_noise")
        _wrap_method(thread, "_stabilize_smart_force", timings, "stabilize_smart_force")
        _wrap_method(thread, "_aggregate_tactile_force", timings, "aggregate_tactile_force")

        # PinchTaskEnv level
        if env is not None:
            _wrap_method(env, "_get_observations", timings, "get_observations")
            if hasattr(env, "_get_observations_fast"):
                _wrap_method(env, "_get_observations_fast", timings, "get_observations")
            _wrap_method(env, "_build_contact_context", timings, "build_contact_context")
            _wrap_method(env, "_scan_contact_metrics_for_site", timings, "scan_contact_metrics_for_site")
            _wrap_method(env, "_get_step_contact_index", timings, "get_step_contact_index")
            if hasattr(env, "_get_kinematic_observations"):
                _wrap_method(env, "_get_kinematic_observations", timings, "get_kinematic_observations")
            _wrap_sensor_processors(env, timings)

        # ---- Measure phase ----
        print(f"  Measuring for {SAMPLE_S}s...")
        time.sleep(SAMPLE_S)

    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)

    # ---- Compute stats ----
    # Reference total: use collect_force_observation_bundle as the denominator
    ref_total_us = sum(timings.get("collect_force_observation_bundle", [0.0])) * 1e6
    if ref_total_us < 1.0:
        print("ERROR: No observe calls recorded. Thread may have died early.", file=sys.stderr)
        return 1

    ops = {}
    for op_name, values in sorted(timings.items()):
        mean_us, std_us, p95_us = _stats([v * 1e6 for v in values])
        total_ms = sum(values) * 1e3
        total_us = sum(values) * 1e6
        share = (total_us / ref_total_us * 100.0) if ref_total_us > 0 else 0.0
        ops[op_name] = {
            "mean_us": round(mean_us, 2),
            "std_us": round(std_us, 2),
            "p95_us": round(p95_us, 2),
            "calls": len(values),
            "total_ms": round(total_ms, 2),
            "share_pct": round(share, 1),
            "category": CATEGORIES.get(op_name, "other"),
        }

    # ---- Category aggregation ----
    cat_totals: dict[str, float] = defaultdict(float)
    for op in ops.values():
        cat_totals[op["category"]] += op["total_ms"]
    cat_total_ms = sum(cat_totals.values())
    categories = {}
    for cat, ms in sorted(cat_totals.items(), key=lambda x: -x[1]):
        categories[cat] = {
            "total_ms": round(ms, 2),
            "share_pct": round(ms / cat_total_ms * 100.0, 1) if cat_total_ms > 0 else 0.0,
        }

    # ---- Print sorted table ----
    print()
    print("=" * 100)
    print("  OBSERVE PIPELINE BREAKDOWN (sorted by share)")
    print("=" * 100)
    header = f"{'Operation':<42} {'Mean(us)':>9} {'Std(us)':>9} {'P95(us)':>9} {'Calls':>7} {'Share%':>7}  {'Category'}"
    print(header)
    print("-" * 100)

    for op_name, o in sorted(ops.items(), key=lambda x: -x[1]["share_pct"]):
        print(
            f"  {op_name:<40} {o['mean_us']:>9.1f} {o['std_us']:>9.1f} {o['p95_us']:>9.1f} {o['calls']:>7d} {o['share_pct']:>6.1f}%  {o['category']}"
        )

    print()
    print("-" * 100)
    print("  CATEGORY SUMMARY")
    print("-" * 100)
    for cat, c in categories.items():
        print(f"  {cat:<40} {c['total_ms']:>9.1f} ms  {c['share_pct']:>6.1f}%")

    total_calls = ops.get("collect_force_observation_bundle", {}).get("calls", 0)
    total_mean = ops.get("collect_force_observation_bundle", {}).get("mean_us", 0)
    print()
    print(f"  Total observe calls: {total_calls}")
    print(f"  Mean per call:       {total_mean:.1f} us")
    print()

    # ---- Save JSON ----
    out_dir = _ROOT_DIR / "data" / "plots" / "observe_profile"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"observe_profile_{ts}.json"

    payload = {
        "timestamp": datetime.now().isoformat(),
        "system": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_physical_cores": os.cpu_count(),
            "python_version": platform.python_version(),
        },
        "xml": xml_rel,
        "scenario": SCENARIO,
        "controller": CONTROLLER,
        "rate_hz": RATE_HZ,
        "speed_scale": SPEED_SCALE,
        "warmup_s": WARMUP_S,
        "sample_s": SAMPLE_S,
        "total_observe_calls": total_calls,
        "operations": ops,
        "categories": categories,
    }

    with open(out_path, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"  Report saved: {out_path}")
    print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

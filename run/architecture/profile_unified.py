"""Unified OPT runtime performance profiler and report generator.

Role in runtime architecture:
    Single entrypoint for all runtime performance analysis: headless profiling,
    cProfile/pyinstrument instrumentation, UI-coupling measurement, CPU
    timescale diagnosis, and comparative report generation.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.paths.PLOTS_DIR`
    - `robot_grasp.robotics.control.inference.actuator_limits.infer_lift_target_bounds`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
    - Preserve lock-safe SharedState access patterns.
"""

from __future__ import annotations

import argparse
import cProfile
import io
import json
import math
import os
import pstats
import statistics
import sys
import textwrap
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# ── Ensure project root is importable ──────────────────────────────────────
_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPT_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

from robot_grasp.config.paths import ASSETS_DIR, PLOTS_DIR
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


# ── Output directory ───────────────────────────────────────────────────────
OUTPUT_DIR = PLOTS_DIR / "performance_profile"


# ═══════════════════════════════════════════════════════════════════════════
#  Shared helpers
# ═══════════════════════════════════════════════════════════════════════════

def discover_xmls() -> list[str]:
    """Return sorted list of usable XML scenario paths relative to ASSETS_DIR."""
    xmls: list[str] = []
    for xml_path in ASSETS_DIR.rglob("*.xml"):
        rel_path = xml_path.relative_to(ASSETS_DIR).as_posix()
        if rel_path.startswith(("mujoco_menagerie/", "pincer/more_finger",
                                "pincer/unused", "robotiq_2f85", "validation")):
            continue
        xmls.append(rel_path)
    return sorted(xmls)


def _safe_mean(values: list[float]) -> float:
    return float(statistics.fmean(values)) if values else 0.0


def _safe_stdev(values: list[float]) -> float:
    return float(statistics.stdev(values)) if len(values) > 1 else 0.0


def _aggregate_dict_means(dicts: list[dict]) -> dict:
    keys = sorted({str(k) for item in dicts for k in dict(item or {}).keys()})
    out = {}
    for key in keys:
        vals = [float(dict(d or {}).get(key, 0.0)) for d in dicts
                if isinstance(d, dict)]
        out[key] = _safe_mean(vals)
    return out


def _wait_for_runtime(state: SharedState, timeout_s: float = 15.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            sim_time = float(dbg.get("sim_time_s", 0.0) or 0.0)
        if sim_time > 0.02:
            return
        time.sleep(0.05)
    raise RuntimeError("Physics runtime did not produce telemetry in time.")


def _request_reset_and_wait(state: SharedState, timeout_s: float = 12.0) -> None:
    with state.lock:
        state.reset_flag = True
        reset_event = getattr(state, "optimization_runtime_reset_event", None)
        if reset_event is not None:
            reset_event.clear()
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return
        time.sleep(0.02)
    raise RuntimeError("Runtime reset did not complete within timeout.")


def _build_shared_state(
    xml_rel: str,
    *,
    controller_type: str = "PID",
    headless: bool = False,
    optimization: bool = True,
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
    controller_rate_hz: float = 0.0,
) -> SharedState:
    """Build a SharedState configured for profiling.

    headless defaults to False so the full telemetry path in
    ``_append_plot_and_debug`` is taken (headless+optimization skips
    ``debug_info`` publication). The renderer still initializes but
    does not render frames unless the scenario explicitly requests it.
    """
    state = SharedState()
    with state.lock:
        state.xml_file = str(xml_rel)
        state.mode = "run"
        state.scenario_id = "manual_hold"
        state.target_force = 1.0
        state.position_target = 0.0
        state.lift_target = 0.0
        state.headless_no_render = bool(headless)
        state.optimization_running = bool(optimization)
        state.optimization_speed_scale = float(speed_scale)
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(
                fidelity_profile or getattr(
                    ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful"
                )
            )
        )
        state.controller_type = str(controller_type).upper()
        if controller_rate_hz > 0.0:
            clipped = float(max(
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, controller_rate_hz),
            ))
            state.controller_sampling_rate_hz = clipped
            if state.controller_type == "MPC":
                state.mpc_controller_sampling_rate_hz = clipped
            else:
                state.pid_controller_sampling_rate_hz = clipped
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)
    return state


# ═══════════════════════════════════════════════════════════════════════════
#  Module A — Stage-level profiling (from generate_flamegraph_report)
# ═══════════════════════════════════════════════════════════════════════════

def collect_stage_timings(
    xml_rel: str,
    warmup_s: float = 3.0,
    sample_s: float = 8.0,
    poll_s: float = 0.08,
    *,
    controller_type: str = "PID",
    headless: bool = False,
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
    controller_rate_hz: float = 0.0,
) -> list[dict]:
    """Run physics, collect runtime_perf snapshots."""
    state = _build_shared_state(
        xml_rel,
        controller_type=controller_type,
        headless=headless,
        speed_scale=speed_scale,
        fidelity_profile=fidelity_profile,
        controller_rate_hz=controller_rate_hz,
    )
    thread = PhysicsThread(state)
    thread.daemon = True
    thread.start()

    try:
        _wait_for_runtime(state)
        time.sleep(warmup_s)

        snapshots = []
        deadline = time.perf_counter() + sample_s
        while time.perf_counter() < deadline:
            with state.lock:
                dbg = dict(getattr(state, "debug_info", {}) or {})
                perf = dict(dbg.get("runtime_perf", {}) or {})
            if perf and perf.get("window_loops", 0) > 0:
                snapshots.append(dict(perf))
            time.sleep(poll_s)
        return snapshots
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)


def aggregate_stage_timings(snapshots: list[dict]) -> dict:
    """Merge runtime_perf snapshots into mean stage timings."""
    if not snapshots:
        return {}

    all_stage_keys: set[str] = set()
    for snap in snapshots:
        all_stage_keys.update(snap.get("stage_avg_ms", {}).keys())

    stage_means_ms = {}
    stage_stds_ms = {}
    for key in sorted(all_stage_keys):
        vals = [float(s.get("stage_avg_ms", {}).get(key, 0.0)) for s in snapshots]
        stage_means_ms[key] = _safe_mean(vals)
        stage_stds_ms[key] = _safe_stdev(vals)

    scalar_keys = [
        "loop_rate_hz", "avg_loop_ms", "sim_seconds_per_wall_second",
        "compute_utilization_pct", "sleep_share_pct",
    ]
    scalars = {}
    for sk in scalar_keys:
        vals = [float(s.get(sk, 0.0)) for s in snapshots]
        scalars[sk] = _safe_mean(vals)

    stage_share_means = {}
    for key in sorted(all_stage_keys):
        vals = [float(s.get("stage_share_pct", {}).get(key, 0.0)) for s in snapshots]
        stage_share_means[key] = _safe_mean(vals)

    return {
        "stage_means_ms": stage_means_ms,
        "stage_stds_ms": stage_stds_ms,
        "stage_share_pct": stage_share_means,
        **scalars,
    }


# ═══════════════════════════════════════════════════════════════════════════
#  Module B — cProfile instrumented run
# ═══════════════════════════════════════════════════════════════════════════

def run_cprofile(
    xml_rel: str,
    duration_s: float = 10.0,
    *,
    controller_type: str = "PID",
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
) -> cProfile.Profile:
    """Profile the physics loop using cProfile."""
    state = _build_shared_state(
        xml_rel,
        controller_type=controller_type,
        speed_scale=speed_scale,
        fidelity_profile=fidelity_profile,
    )

    profiler = cProfile.Profile()
    thread = PhysicsThread(state)
    thread.daemon = True

    profiler.enable()
    thread.start()
    try:
        _wait_for_runtime(state)
        time.sleep(duration_s)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)
        profiler.disable()

    return profiler


# ═══════════════════════════════════════════════════════════════════════════
#  Module C — pyinstrument instrumented run
# ═══════════════════════════════════════════════════════════════════════════

def run_pyinstrument(xml_rel: str, duration_s: float = 10.0) -> str:
    """Profile using pyinstrument and return HTML output."""
    import pyinstrument

    state = _build_shared_state(xml_rel)
    profiler = pyinstrument.Profiler()
    thread = PhysicsThread(state)
    thread.daemon = True

    profiler.start()
    thread.start()
    try:
        _wait_for_runtime(state)
        time.sleep(duration_s)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)
        profiler.stop()

    return profiler.output_html()


# ═══════════════════════════════════════════════════════════════════════════
#  Module D — Runtime pipeline scaling (from profile_runtime_pipeline)
# ═══════════════════════════════════════════════════════════════════════════

def profile_speed_scale(
    state: SharedState,
    scale: float,
    warmup_s: float = 1.2,
    sample_s: float = 3.5,
    poll_s: float = 0.05,
) -> dict:
    """Measure runtime metrics at a given speed scale."""
    with state.lock:
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)
        state.runtime_sample_drop_count = 0
        runtime_queue = getattr(state, "runtime_sample_queue", None)
        if runtime_queue is not None:
            runtime_queue.clear()

    _request_reset_and_wait(state)

    time.sleep(max(0.1, warmup_s))

    perf_windows: list[dict] = []
    effective_rates: list[float] = []
    efficiencies: list[float] = []
    controller_strides: list[float] = []
    controller_rates: list[float] = []
    controller_period_errors: list[float] = []

    deadline = time.perf_counter() + max(0.25, sample_s)
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            rp = dict(dbg.get("runtime_perf", {}) or {})
            if rp:
                perf_windows.append(rp)
            try:
                effective_rates.append(float(dbg.get("optimization_effective_sim_rate", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                efficiencies.append(float(dbg.get("optimization_speed_efficiency", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_strides.append(float(dbg.get("controller_update_stride", 1.0) or 1.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_rates.append(float(dbg.get("controller_effective_rate_hz", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_period_errors.append(float(dbg.get("controller_period_error_pct", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
        time.sleep(max(0.001, poll_s))

    stage_avg_ms = _aggregate_dict_means([dict(w.get("stage_avg_ms", {}) or {}) for w in perf_windows])
    stage_share_pct = _aggregate_dict_means([dict(w.get("stage_share_pct", {}) or {}) for w in perf_windows])

    avg_loop_hz = _safe_mean([float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows])
    avg_sim_per_wall = _safe_mean([float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows])
    avg_compute_util = _safe_mean([float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows])

    with state.lock:
        drop_count = int(getattr(state, "runtime_sample_drop_count", 0))
        backlog = int(len(getattr(state, "runtime_sample_queue", [])))

    return {
        "speed_scale": float(scale),
        "window_count": len(perf_windows),
        "avg_loop_hz": float(avg_loop_hz),
        "avg_sim_per_wall": float(avg_sim_per_wall),
        "avg_compute_util_pct": float(avg_compute_util),
        "avg_effective_sim_rate": float(_safe_mean(effective_rates)),
        "avg_speed_efficiency": float(_safe_mean(efficiencies)),
        "avg_controller_stride": float(_safe_mean(controller_strides)),
        "avg_controller_rate_hz": float(_safe_mean(controller_rates)),
        "avg_controller_period_err_pct": float(_safe_mean(controller_period_errors)),
        "sample_queue_drop_count": int(drop_count),
        "sample_queue_backlog": int(backlog),
        "stage_avg_ms": stage_avg_ms,
        "stage_share_pct": stage_share_pct,
    }


def _normalize_scale_payload(payload: dict) -> dict:
    out = dict(payload)
    sim_per_wall = float(out.get("avg_sim_per_wall", 0.0) or 0.0)
    out.setdefault("avg_sim_seconds_per_wall_second", sim_per_wall)
    out.setdefault(
        "avg_wall_seconds_per_sim_second",
        (1.0 / max(1e-9, sim_per_wall)) if sim_per_wall > 0.0 else 0.0,
    )
    out.setdefault("avg_compute_utilization_pct", float(out.get("avg_compute_util_pct", 0.0) or 0.0))
    out.setdefault("avg_optimization_effective_sim_rate", float(out.get("avg_effective_sim_rate", 0.0) or 0.0))
    out.setdefault("avg_controller_update_stride", float(out.get("avg_controller_stride", 1.0) or 1.0))
    out.setdefault("avg_controller_effective_rate_hz", float(out.get("avg_controller_rate_hz", 0.0) or 0.0))
    out.setdefault(
        "avg_controller_period_error_pct",
        float(out.get("avg_controller_period_err_pct", 0.0) or 0.0),
    )

    backlog = float(out.get("sample_queue_backlog", 0.0) or 0.0)
    out.setdefault("avg_sample_queue_backlog", backlog)
    out.setdefault("max_sample_queue_backlog", backlog)
    out.setdefault("sample_queue_drop_count", int(out.get("sample_queue_drop_count", 0) or 0))

    if "top_bottlenecks" not in out:
        stage_share = dict(out.get("stage_share_pct", {}) or {})
        ranked = sorted(stage_share.items(), key=lambda item: float(item[1]), reverse=True)
        out["top_bottlenecks"] = [
            {"stage": str(stage), "share_pct": float(share)}
            for stage, share in ranked[:6]
        ]
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  Module E — UI-coupling profiling (from profile_runtime_ui_coupling)
# ═══════════════════════════════════════════════════════════════════════════

def _ui_materialize_from_sample(state: SharedState, sample: dict) -> None:
    def _f(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    t = _f(sample.get("time"))
    state.plot_data["time"].append(t)
    state.plot_data["target_force"].append(_f(sample.get("target_force")))
    state.plot_data["meas_force"].append(_f(sample.get("smart_force")))
    state.plot_data["force_filtered"].append(_f(sample.get("smart_force")))
    state.plot_data["force_raw_aggregate"].append(_f(sample.get("raw_smart_force")))
    state.plot_data["force_raw_peak"].append(_f(sample.get("raw_peak_force")))
    state.plot_data["force_ideal"].append(_f(sample.get("raw_ideal_force")))
    state.plot_data["ctrl_error"].append(_f(sample.get("ctrl_error")))
    state.plot_data["ctrl_total"].append(_f(sample.get("ctrl_total")))
    state.plot_data["ctrl_p"].append(_f(sample.get("ctrl_p")))
    state.plot_data["ctrl_i"].append(_f(sample.get("ctrl_i")))
    state.plot_data["ctrl_d"].append(_f(sample.get("ctrl_d")))

    tactile_raw = dict(sample.get("tactile_raw_map", {}) or {})
    tactile_noisy = dict(sample.get("tactile_noisy_map", {}) or {})
    tactile_force = dict(sample.get("tactile_force_map", {}) or {})
    torque = dict(sample.get("torque_map", {}) or {})

    for ch in list(getattr(state, "tactile_channels", [])):
        raw_buf = state.tactile_data.get(ch)
        if raw_buf is not None:
            raw_buf.append(_f(tactile_raw.get(ch)))
        noisy_buf = state.tactile_data_noisy.get(ch)
        if noisy_buf is not None:
            noisy_buf.append(_f(tactile_noisy.get(ch)))
        force_buf = state.tactile_force_data.get(ch)
        if force_buf is not None:
            force_buf.append(_f(tactile_force.get(ch)))

    for ch in list(getattr(state, "torque_channels", [])):
        buf = state.torque_data.get(ch)
        if buf is not None:
            buf.append(_f(torque.get(ch)))


def _run_ui_workload(
    state: SharedState,
    stop_event: threading.Event,
    mode: str,
    update_hz: float,
    stats: dict,
) -> None:
    period_s = float(1.0 / max(1e-3, float(update_hz)))
    while not stop_event.is_set():
        t0 = time.perf_counter()
        drained = 0

        with state.lock:
            queue = getattr(state, "runtime_sample_queue", None)
            if queue is not None and mode in {"drain", "materialize"}:
                while queue:
                    sample = queue.popleft()
                    if isinstance(sample, dict):
                        _ui_materialize_from_sample(state, sample)
                    drained += 1

        elapsed_ms = 1000.0 * (time.perf_counter() - t0)
        stats["iterations"] += 1
        stats["drained_total"] += int(drained)
        stats["work_ms"].append(float(elapsed_ms))

        sleep_s = period_s - (time.perf_counter() - t0)
        if sleep_s > 1e-6:
            time.sleep(sleep_s)


def profile_ui_coupling(
    state: SharedState,
    *,
    scale: float,
    fidelity_profile: str,
    headless_no_render: bool,
    ui_mode: str,
    ui_update_hz: float = 60.0,
    warmup_s: float = 1.2,
    sample_s: float = 4.0,
    poll_s: float = 0.05,
) -> dict:
    """Measure runtime under various UI-coupling conditions."""
    with state.lock:
        state.headless_no_render = bool(headless_no_render)
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(fidelity_profile or "faithful")
        )
        state.runtime_sample_drop_count = 0
        runtime_queue = getattr(state, "runtime_sample_queue", None)
        if runtime_queue is not None:
            runtime_queue.clear()

    _request_reset_and_wait(state)

    stop_event = threading.Event()
    ui_stats = {"iterations": 0, "drained_total": 0, "work_ms": []}
    ui_thread = None
    if ui_mode in {"drain", "materialize"}:
        ui_thread = threading.Thread(
            target=_run_ui_workload,
            args=(state, stop_event, str(ui_mode), float(ui_update_hz), ui_stats),
            daemon=True,
        )
        ui_thread.start()

    time.sleep(max(0.1, warmup_s))

    perf_windows: list[dict] = []
    queue_backlogs: list[float] = []
    deadline = time.perf_counter() + max(0.25, sample_s)
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            rp = dict(dbg.get("runtime_perf", {}) or {})
            if rp:
                perf_windows.append(rp)
            rq = getattr(state, "runtime_sample_queue", None)
            if rq is not None:
                queue_backlogs.append(float(len(rq)))
        time.sleep(max(0.001, poll_s))

    stop_event.set()
    if ui_thread is not None:
        ui_thread.join(timeout=2.0)

    with state.lock:
        drop_count = int(getattr(state, "runtime_sample_drop_count", 0))

    sim_per_wall = _safe_mean([float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows])
    loop_hz = _safe_mean([float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows])
    compute_util = _safe_mean([float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows])

    stage_share = {}
    if perf_windows:
        keys = sorted({str(k) for w in perf_windows for k in dict(w.get("stage_share_pct", {}) or {}).keys()})
        for key in keys:
            vals = [float(dict(w.get("stage_share_pct", {}) or {}).get(key, 0.0)) for w in perf_windows]
            stage_share[key] = _safe_mean(vals)

    return {
        "variant": f"{'headless' if headless_no_render else 'render'}_{ui_mode}",
        "headless_no_render": bool(headless_no_render),
        "ui_mode": str(ui_mode),
        "avg_sim_per_wall": float(sim_per_wall),
        "avg_loop_hz": float(loop_hz),
        "avg_compute_util_pct": float(compute_util),
        "avg_queue_backlog": float(_safe_mean(queue_backlogs)),
        "max_queue_backlog": float(max(queue_backlogs) if queue_backlogs else 0.0),
        "queue_drop_count": int(drop_count),
        "ui_iterations": int(ui_stats["iterations"]),
        "ui_drained_total": int(ui_stats["drained_total"]),
        "ui_avg_work_ms": float(_safe_mean(ui_stats["work_ms"])),
        "ui_max_work_ms": float(max(ui_stats["work_ms"]) if ui_stats["work_ms"] else 0.0),
        "stage_share_pct": stage_share,
    }


def _normalize_ui_payload(payload: dict, variant_name: str) -> dict:
    out = dict(payload)
    out["variant"] = str(variant_name)

    sim_per_wall = float(out.get("avg_sim_per_wall", 0.0) or 0.0)
    out.setdefault("avg_sim_seconds_per_wall_second", sim_per_wall)
    out.setdefault("avg_compute_utilization_pct", float(out.get("avg_compute_util_pct", 0.0) or 0.0))
    out.setdefault("avg_sample_queue_backlog", float(out.get("avg_queue_backlog", 0.0) or 0.0))
    out.setdefault("max_sample_queue_backlog", float(out.get("max_queue_backlog", 0.0) or 0.0))
    out.setdefault("sample_queue_drop_count", int(out.get("queue_drop_count", 0) or 0))
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  Module F — CPU timescale diagnosis (from diagnose_timescale_cpu)
# ═══════════════════════════════════════════════════════════════════════════

def measure_cpu_at_scale(
    state: SharedState,
    scale: float,
    warmup_s: float = 1.5,
    measure_s: float = 4.0,
) -> dict:
    """Measure CPU/wall/sim ratios at a given speed scale."""
    with state.lock:
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)

    _request_reset_and_wait(state)
    time.sleep(warmup_s)

    with state.lock:
        dbg_before = dict(getattr(state, "debug_info", {}) or {})
        sim_before = float(dbg_before.get("sim_time_s", 0.0) or 0.0)

    wall_before = time.perf_counter()
    proc_before = time.process_time()
    time.sleep(measure_s)
    wall_after = time.perf_counter()
    proc_after = time.process_time()

    with state.lock:
        dbg_after = dict(getattr(state, "debug_info", {}) or {})
        sim_after = float(dbg_after.get("sim_time_s", 0.0) or 0.0)
        rp = dict(dbg_after.get("runtime_perf", {}) or {})

    wall_elapsed = wall_after - wall_before
    cpu_elapsed = proc_after - proc_before
    sim_elapsed = sim_after - sim_before

    return {
        "speed_scale": float(scale),
        "wall_s": round(wall_elapsed, 4),
        "cpu_s": round(cpu_elapsed, 4),
        "sim_s": round(sim_elapsed, 4),
        "sim_per_wall": round(sim_elapsed / max(1e-9, wall_elapsed), 3),
        "cpu_per_wall": round(cpu_elapsed / max(1e-9, wall_elapsed), 4),
        "cpu_util_pct": round(100.0 * cpu_elapsed / max(1e-9, wall_elapsed), 2),
        "loop_rate_hz": float(rp.get("loop_rate_hz", 0.0) or 0.0),
        "sleep_share_pct": float(rp.get("sleep_share_pct", 0.0) or 0.0),
    }


# ═══════════════════════════════════════════════════════════════════════════
#  Module G — DearPyGUI live-UI profiling
# ═══════════════════════════════════════════════════════════════════════════

def profile_with_dearpygui(
    xml_rel: str,
    *,
    controller_type: str = "PID",
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
    warmup_s: float = 5.0,
    sample_s: float = 10.0,
    poll_s: float = 0.1,
    ui_fps: float = 60.0,
) -> dict:
    """Run with a live DearPyGUI window and measure performance impact.

    Starts the full UI stack (PhysicsThread + UIManager + DearPyGUI render
    loop) on the main thread, collects runtime perf samples in a background
    poller thread, then signals quit after the measurement window.
    """
    from robot_grasp.ui.dashboard import UIManager

    state = SharedState()
    state.xml_file = str(xml_rel)
    state.mode = "run"
    state.scenario_id = "manual_hold"
    state.target_force = float(ui_defaults.DEFAULT_TARGET_FORCE)
    state.position_target = 0.0
    state.lift_target = 0.0
    state.optimization_running = True
    state.optimization_speed_scale = float(speed_scale)
    state.optimization_fidelity_profile = str(
        ui_defaults.canonical_optimization_fidelity_profile(
            fidelity_profile or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")
        )
    )
    state.controller_type = str(controller_type).upper()
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    # Load preferences for realistic UI state
    try:
        state.load_plot_preferences()
        state.load_sensor_preferences()
    except Exception:
        pass

    physics_worker = PhysicsThread(state)
    physics_worker.start()

    available_xmls = UIManager.discover_xmls()
    ui = UIManager(state, available_xmls)
    ui.build()

    # Poller thread collects perf snapshots while DearPyGUI renders
    perf_snapshots: list[dict] = []
    debug_snapshots: list[dict] = []
    poll_stop = threading.Event()

    def _poller():
        # Wait for warmup
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < warmup_s and not poll_stop.is_set():
            time.sleep(0.1)

        deadline = time.perf_counter() + sample_s
        while time.perf_counter() < deadline and not poll_stop.is_set():
            with state.lock:
                dbg = dict(getattr(state, "debug_info", {}) or {})
                rp = dict(dbg.get("runtime_perf", {}) or {})
                if rp and rp.get("window_loops", 0) > 0:
                    perf_snapshots.append(rp)
                    debug_snapshots.append({
                        "sim_time_s": float(dbg.get("sim_time_s", 0.0) or 0.0),
                        "controller_stride": int(dbg.get("controller_update_stride", 1) or 1),
                        "controller_rate_hz": float(dbg.get("controller_effective_rate_hz", 0.0) or 0.0),
                        "opt_speed_eff": float(dbg.get("optimization_speed_efficiency", 0.0) or 0.0),
                    })
            time.sleep(poll_s)

        # Signal DearPyGUI to stop after measurement
        with state.lock:
            state.mode = "quit"

    poller_thread = threading.Thread(target=_poller, daemon=True)
    poller_thread.start()

    # DearPyGUI runs on main thread — blocks until state.mode == "quit"
    try:
        ui.run()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        poll_stop.set()
        poller_thread.join(timeout=3.0)

    # Aggregate results
    agg = aggregate_stage_timings(perf_snapshots)
    return {
        "mode": "dearpygui_live",
        "xml": str(xml_rel),
        "controller_type": str(controller_type),
        "speed_scale": float(speed_scale),
        "snapshot_count": len(perf_snapshots),
        "aggregate": agg,
        "debug_samples": debug_snapshots,
    }


# ═══════════════════════════════════════════════════════════════════════════
#  Flame graph + chart generation (from generate_flamegraph_report)
# ═══════════════════════════════════════════════════════════════════════════

_STAGE_COLORS = {
    "env_step": "#e74c3c", "observe": "#3498db", "controller_advance": "#2ecc71",
    "action_build": "#f39c12", "telemetry_publish": "#9b59b6", "render": "#1abc9c",
    "sleep": "#95a5a6", "optimization_pace": "#bdc3c7", "state_snapshot": "#e67e22",
    "reset_apply": "#d35400", "controller_refresh": "#16a085",
    "scenario_sync": "#2980b9", "speed_scale": "#8e44ad",
    "scenario_target_sync": "#c0392b", "controller_measurement_publish": "#27ae60",
    "controller_snapshot": "#f1c40f", "scenario_pause_check": "#7f8c8d",
    "pause_refresh": "#34495e",
}


def _stage_color(name: str) -> str:
    return _STAGE_COLORS.get(name, f"#{hash(name) % 0xFFFFFF:06x}")


def _build_flame_lines(stats: pstats.Stats) -> list[str]:
    lines = []
    raw = stats.stats
    for (file, line, func_name), (cc, nc, tt, ct, callers) in raw.items():
        func_label = f"{os.path.basename(file)}:{func_name}"
        if callers:
            for (cfile, cline, cfunc), caller_data in callers.items():
                caller_label = f"{os.path.basename(cfile)}:{cfunc}"
                weight = int(max(1, caller_data[2] * 1_000_000))
                lines.append(f"{caller_label};{func_label} {weight}")
        else:
            weight = int(max(1, tt * 1_000_000))
            lines.append(f"{func_label} {weight}")
    return lines


def _generate_flame_svg(folded_lines: list[str], title: str = "OPT Runtime Flame Graph") -> str:
    root: dict = {"name": "all", "value": 0, "children": {}}
    for line in folded_lines:
        parts = line.rsplit(" ", 1)
        if len(parts) != 2:
            continue
        stack_str, count_str = parts
        try:
            count = int(count_str)
        except ValueError:
            continue
        frames = stack_str.split(";")
        node = root
        node["value"] += count
        for frame in frames:
            if frame not in node["children"]:
                node["children"][frame] = {"name": frame, "value": 0, "children": {}}
            node = node["children"][frame]
            node["value"] += count

    rects: list[dict] = []
    total = max(1, root["value"])

    def _flatten(node, depth, x_offset, total_w):
        w = (node["value"] / total) * total_w
        if w < 0.5:
            return
        rects.append({
            "x": x_offset, "y": depth, "w": w, "name": node["name"],
            "value": node["value"], "pct": 100.0 * node["value"] / total,
        })
        child_x = x_offset
        for child in sorted(node["children"].values(), key=lambda c: -c["value"]):
            _flatten(child, depth + 1, child_x, total_w)
            child_x += (child["value"] / total) * total_w

    canvas_w = 1200
    _flatten(root, 0, 0, canvas_w)
    max_depth = max((r["y"] for r in rects), default=0) + 1
    row_h = 18
    canvas_h = max_depth * row_h + 80

    def _color(name: str) -> str:
        h = hash(name) & 0xFFFFFF
        return f"rgb({200 + h % 55},{80 + (h >> 8) % 80},{30 + (h >> 16) % 40})"

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" font-family="monospace" font-size="11">',
        f'<rect width="100%" height="100%" fill="#f8f8f8"/>',
        f'<text x="{canvas_w//2}" y="16" text-anchor="middle" font-size="14" '
        f'font-weight="bold" fill="#333">{title}</text>',
    ]

    y_base = canvas_h - 40
    for r in rects:
        rx, ry = r["x"], y_base - (r["y"] + 1) * row_h
        rw = max(0.5, r["w"] - 0.5)
        label = r["name"]
        if len(label) * 7 > rw:
            label = label[:max(1, int(rw / 7))] + ".."
        tooltip = f'{r["name"]} ({r["pct"]:.1f}%, {r["value"]/1e6:.3f}s)'
        svg_lines.append(
            f'<g><title>{tooltip}</title>'
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{row_h - 1}" '
            f'fill="{_color(r["name"])}" rx="1"/>'
        )
        if rw > 20:
            svg_lines.append(
                f'<text x="{rx + 2:.1f}" y="{ry + 13:.1f}" fill="#000">{label}</text>'
            )
        svg_lines.append("</g>")

    svg_lines.append("</svg>")
    return "\n".join(svg_lines)


def generate_bar_chart(agg: dict, out_path: Path) -> None:
    stages = agg.get("stage_means_ms", {})
    items = [(k, v) for k, v in sorted(stages.items(), key=lambda x: -x[1]) if v > 0.001]
    if not items:
        return

    names = [k.replace("_", " ") for k, _ in items]
    values = [v for _, v in items]
    stds = [agg.get("stage_stds_ms", {}).get(k, 0.0) for k, _ in items]
    colors = [_stage_color(k) for k, _ in items]

    fig, ax = plt.subplots(figsize=(10, max(3, len(items) * 0.5)))
    y_pos = np.arange(len(items))
    ax.barh(y_pos, values, xerr=stds, color=colors, edgecolor="white", height=0.7, capsize=3)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=9)
    ax.set_xlabel("Mean Duration (ms)", fontsize=10)
    ax.set_title("OPT Runtime — Per-Stage Execution Time", fontsize=12, fontweight="bold")
    ax.invert_yaxis()
    ax.grid(axis="x", alpha=0.3)
    for i, (v, s) in enumerate(zip(values, stds)):
        ax.text(v + s + 0.02, i, f"{v:.3f} ms", va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_pie_chart(agg: dict, out_path: Path) -> None:
    shares = agg.get("stage_share_pct", {})
    items = [(k, v) for k, v in sorted(shares.items(), key=lambda x: -x[1]) if v > 0.1]
    if not items:
        return

    labels = [k.replace("_", " ") for k, _ in items]
    values = [v for _, v in items]
    colors = [_stage_color(k) for k, _ in items]

    fig, ax = plt.subplots(figsize=(8, 8))
    wedges, texts, autotexts = ax.pie(
        values, labels=None, colors=colors, autopct="%1.1f%%",
        startangle=140, pctdistance=0.8,
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
    )
    for at in autotexts:
        at.set_fontsize(8)
    ax.legend(wedges, labels, title="Pipeline Stages", loc="center left",
              bbox_to_anchor=(1.0, 0.5), fontsize=8)
    ax.set_title("OPT Runtime — Stage Share", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_stacked_bar(agg: dict, out_path: Path) -> None:
    stages = agg.get("stage_means_ms", {})
    items = [(k, v) for k, v in sorted(stages.items(), key=lambda x: -x[1]) if v > 0.001]
    if not items:
        return

    fig, ax = plt.subplots(figsize=(12, 2.5))
    left = 0.0
    for name, val in items:
        ax.barh(0, val, left=left, color=_stage_color(name), edgecolor="white", height=0.6,
                label=name.replace("_", " "))
        if val > 0.1:
            ax.text(left + val / 2, 0, f"{val:.2f}", ha="center", va="center",
                    fontsize=7, color="white", fontweight="bold")
        left += val
    ax.set_xlim(0, left * 1.05)
    ax.set_xlabel("Execution Time (ms)", fontsize=10)
    ax.set_yticks([])
    ax.set_title("Single Loop — Stacked Stage Breakdown", fontsize=11, fontweight="bold")
    ax.legend(loc="upper right", fontsize=7, ncol=3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_cprofile_chart(stats: pstats.Stats, out_path: Path, top_n: int = 25) -> list[dict]:
    func_list = []
    for (file, line, func), (cc, nc, tt, ct, callers) in sorted(
        stats.stats.items(), key=lambda x: -x[1][3]
    )[:top_n]:
        func_list.append({
            "function": f"{os.path.basename(file)}:{func}",
            "ncalls": nc, "tottime_s": tt, "cumtime_s": ct,
        })
    if not func_list:
        return func_list

    names = [f["function"] for f in func_list]
    cum = [f["cumtime_s"] for f in func_list]
    own = [f["tottime_s"] for f in func_list]

    fig, ax = plt.subplots(figsize=(11, max(4, len(names) * 0.35)))
    y_pos = np.arange(len(names))
    ax.barh(y_pos, cum, color="#e74c3c", alpha=0.7, height=0.7, label="Cumulative")
    ax.barh(y_pos, own, color="#3498db", alpha=0.8, height=0.5, label="Own time")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=7)
    ax.set_xlabel("Time (s)", fontsize=10)
    ax.set_title(f"Top {top_n} Functions (cProfile)", fontsize=12, fontweight="bold")
    ax.invert_yaxis()
    ax.legend(fontsize=9)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)
    return func_list


def generate_comparison_chart(results: dict, out_path: Path) -> None:
    """Bar chart comparing headless vs UI-coupled vs DearPyGUI loop rates."""
    labels = []
    loop_rates = []
    sim_per_wall = []

    for key in ("headless", "ui_coupling_materialize", "dearpygui_live"):
        entry = results.get(key)
        if entry is None:
            continue
        agg = entry.get("aggregate", entry)
        labels.append(key.replace("_", " ").title())
        loop_rates.append(float(agg.get("loop_rate_hz", 0.0)))
        sim_per_wall.append(float(agg.get("sim_seconds_per_wall_second", 0.0)))

    if not labels:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))

    x = np.arange(len(labels))
    ax1.bar(x, loop_rates, color=["#2ecc71", "#3498db", "#e74c3c"][:len(labels)], edgecolor="white")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9)
    ax1.set_ylabel("Loop Rate (Hz)")
    ax1.set_title("Physics Loop Rate by Mode", fontweight="bold")
    for i, v in enumerate(loop_rates):
        ax1.text(i, v + max(loop_rates) * 0.02, f"{v:.0f}", ha="center", fontsize=9)

    ax2.bar(x, sim_per_wall, color=["#2ecc71", "#3498db", "#e74c3c"][:len(labels)], edgecolor="white")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9)
    ax2.set_ylabel("Sim/Wall Ratio")
    ax2.set_title("Simulation Throughput by Mode", fontweight="bold")
    for i, v in enumerate(sim_per_wall):
        ax2.text(i, v + max(sim_per_wall) * 0.02, f"{v:.2f}", ha="center", fontsize=9)

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


# ═══════════════════════════════════════════════════════════════════════════
#  Main orchestrator
# ═══════════════════════════════════════════════════════════════════════════

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="OPT Unified Performance Profiler",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Suites (--suite):
              full          Run all modules: stages, cProfile, pyinstrument,
                            speed scaling, UI coupling, CPU diagnosis, DearPyGUI
              headless      Headless profiling only (stages + cProfile + pyinstrument)
              ui            UI-coupling variants + DearPyGUI live profiling
              scaling       Speed-scale sweep + CPU diagnosis
              quick         Stage timings + cProfile only (fast iteration)

            Examples:
              python profile_unified.py --suite full --duration 10
              python profile_unified.py --suite ui --duration 8
              python profile_unified.py --suite quick --duration 5 --controller PID
        """),
    )
    parser.add_argument("--xml", type=str, default=None)
    parser.add_argument("--controller", type=str, default="PID", help="PID or MPC")
    parser.add_argument("--controller-rate-hz", type=float, default=0.0)
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--warmup", type=float, default=3.0)
    parser.add_argument("--poll-s", type=float, default=0.05,
                        help="Runtime telemetry poll interval in seconds")
    parser.add_argument("--suite", type=str, default="full",
                        choices=["full", "headless", "ui", "scaling", "quick"])
    parser.add_argument("--scales", type=str, default="1,2,4,8,12,15")
    parser.add_argument("--scale", type=float, default=15.0,
                        help="Optimization speed scale used by --suite ui")
    parser.add_argument("--ui-update-hz", type=float, default=60.0,
                        help="Synthetic UI consumer rate for --suite ui")
    parser.add_argument("--cpu-headless-scale", type=float, default=15.0,
                        help="Additional headless-no-render CPU diagnosis scale for --suite scaling")
    parser.add_argument("--fidelity-profile", type=str, default="")
    parser.add_argument("--skip-cprofile", action="store_true")
    parser.add_argument("--skip-pyinstrument", action="store_true")
    parser.add_argument("--skip-dearpygui", action="store_true",
                        help="Skip DearPyGUI live profiling (useful on headless CI)")
    parser.add_argument("--output-dir", type=str, default="")
    parser.add_argument("--tag", type=str, default="",
                        help="Optional tag appended to output directory name")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    xmls = discover_xmls()
    if not xmls:
        print("ERROR: No XML scenarios found.", file=sys.stderr)
        return 1
    xml_rel = args.xml or xmls[0]

    # Output directory
    tag = f"_{args.tag}" if args.tag else ""
    out_dir = Path(args.output_dir) if args.output_dir else OUTPUT_DIR
    out_dir = out_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}{tag}"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Also maintain a "latest" symlink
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
            "suite": suite,
            "xml": xml_rel,
            "controller": controller,
            "duration_s": args.duration,
            "warmup_s": args.warmup,
            "timestamp": datetime.now().isoformat(),
            "python_version": sys.version.split()[0],
            "platform": sys.platform,
        }
    }

    step = 0

    # ── Stage timings (always) ───────────────────────────────────────
    step += 1
    print(f"[{step}] Collecting stage-level timings (headless)...")
    snapshots = collect_stage_timings(
        xml_rel, warmup_s=args.warmup, sample_s=args.duration,
        poll_s=args.poll_s,
        controller_type=controller, fidelity_profile=fidelity,
        controller_rate_hz=args.controller_rate_hz,
    )
    agg = aggregate_stage_timings(snapshots)
    results["headless"] = {"snapshots": snapshots, "aggregate": agg}
    print(f"    {len(snapshots)} snapshots, loop_rate={agg.get('loop_rate_hz', 0):.0f} Hz")

    # Charts
    generate_bar_chart(agg, out_dir / "stage_bar_chart.png")
    generate_pie_chart(agg, out_dir / "stage_pie_chart.png")
    generate_stacked_bar(agg, out_dir / "stage_stacked_bar.png")

    # ── cProfile ─────────────────────────────────────────────────────
    top_functions: list[dict] = []
    if suite in ("full", "headless", "quick") and not args.skip_cprofile:
        step += 1
        print(f"[{step}] Running cProfile instrumented session...")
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

        # Flame graph
        step += 1
        print(f"[{step}] Generating flame graph SVG...")
        folded = _build_flame_lines(stats)
        (out_dir / "flamegraph.svg").write_text(_generate_flame_svg(folded))
        (out_dir / "flamegraph_folded.txt").write_text("\n".join(folded))

    # ── pyinstrument ─────────────────────────────────────────────────
    if suite in ("full", "headless") and not args.skip_pyinstrument:
        step += 1
        print(f"[{step}] Running pyinstrument session...")
        html = run_pyinstrument(xml_rel, duration_s=args.duration)
        (out_dir / "pyinstrument_calltree.html").write_text(html)

    # ── Speed-scale sweep ────────────────────────────────────────────
    if suite in ("full", "scaling"):
        scales = [float(t.strip()) for t in args.scales.split(",") if t.strip()]
        if scales:
            step += 1
            print(f"[{step}] Speed-scale sweep: {scales}")
            state = _build_shared_state(
                xml_rel, controller_type=controller,
                fidelity_profile=fidelity, controller_rate_hz=args.controller_rate_hz,
            )
            thread = PhysicsThread(state)
            thread.daemon = True
            thread.start()
            _wait_for_runtime(state)

            scale_results = []
            for s in scales:
                r = _normalize_scale_payload(
                    profile_speed_scale(
                        state,
                        s,
                        warmup_s=args.warmup,
                        sample_s=args.duration,
                        poll_s=args.poll_s,
                    )
                )
                scale_results.append(r)
                print(f"    scale={s:.0f}x loop_hz={r['avg_loop_hz']:.0f} "
                      f"sim/wall={r['avg_sim_seconds_per_wall_second']:.2f} "
                      f"eff={r['avg_speed_efficiency']:.3f}")

            results["speed_scaling"] = scale_results

            # CPU diagnosis at same scales
            step += 1
            print(f"[{step}] CPU timescale diagnosis...")
            cpu_results = []
            for s in scales:
                r = measure_cpu_at_scale(
                    state,
                    s,
                    warmup_s=args.warmup,
                    measure_s=args.duration,
                )
                cpu_results.append(r)
                print(f"    scale={s:.0f}x cpu/wall={r['cpu_per_wall']:.3f} "
                      f"cpu_util={r['cpu_util_pct']:.1f}%")

            with state.lock:
                state.headless_no_render = True
            headless_row = measure_cpu_at_scale(
                state,
                float(args.cpu_headless_scale),
                warmup_s=args.warmup,
                measure_s=args.duration,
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

    # ── UI coupling ──────────────────────────────────────────────────
    if suite in ("full", "ui"):
        step += 1
        print(f"[{step}] UI-coupling variants...")

        state = _build_shared_state(
            xml_rel, controller_type=controller, headless=False,
            speed_scale=args.scale, fidelity_profile=fidelity,
            controller_rate_hz=args.controller_rate_hz,
        )
        thread = PhysicsThread(state)
        thread.daemon = True
        thread.start()
        _wait_for_runtime(state)

        variants = [
            {"name": "physics_headless_no_render", "headless": True, "ui_mode": "none"},
            {"name": "render_no_ui_consumer", "headless": False, "ui_mode": "none"},
            {"name": "render_ui_drain_only", "headless": False, "ui_mode": "drain"},
            {"name": "render_ui_drain_and_materialize", "headless": False, "ui_mode": "materialize"},
        ]

        coupling_results = []
        for v in variants:
            r = _normalize_ui_payload(
                profile_ui_coupling(
                    state,
                    scale=args.scale,
                    fidelity_profile=fidelity,
                    headless_no_render=v["headless"],
                    ui_mode=v["ui_mode"],
                    ui_update_hz=args.ui_update_hz,
                    warmup_s=args.warmup,
                    sample_s=args.duration,
                    poll_s=args.poll_s,
                ),
                v["name"],
            )
            coupling_results.append(r)
            print(f"    {r['variant']}: sim/wall={r['avg_sim_seconds_per_wall_second']:.2f} "
                  f"drops={r['sample_queue_drop_count']} ui_ms={r['ui_avg_work_ms']:.3f}")

        results["ui_coupling"] = coupling_results

        # Promote the materialize variant for comparison chart
        mat = next((r for r in coupling_results if "materialize" in r.get("variant", "")), None)
        if mat:
            results["ui_coupling_materialize"] = {"aggregate": {
                "loop_rate_hz": mat["avg_loop_hz"],
                "sim_seconds_per_wall_second": mat["avg_sim_per_wall"],
            }}

        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)

    # ── DearPyGUI live profiling ─────────────────────────────────────
    if suite in ("full", "ui") and not args.skip_dearpygui:
        step += 1
        print(f"[{step}] DearPyGUI live profiling (window will open)...")
        dpg_result = profile_with_dearpygui(
            xml_rel, controller_type=controller, speed_scale=1.0,
            fidelity_profile=fidelity, warmup_s=args.warmup, sample_s=args.duration,
            poll_s=args.poll_s,
        )
        results["dearpygui_live"] = dpg_result
        dpg_agg = dpg_result.get("aggregate", {})
        print(f"    {dpg_result['snapshot_count']} snapshots, "
              f"loop_rate={dpg_agg.get('loop_rate_hz', 0):.0f} Hz")

    # ── Comparison chart ─────────────────────────────────────────────
    if any(k in results for k in ("headless", "ui_coupling_materialize", "dearpygui_live")):
        # Ensure headless has the right shape for comparison
        if "headless" in results and "aggregate" in results["headless"]:
            pass  # Already correct
        generate_comparison_chart(results, out_dir / "mode_comparison.png")

    # ── Save full JSON ───────────────────────────────────────────────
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

    # ── Summary ──────────────────────────────────────────────────────
    print(f"\n{'=' * 60}")
    print(f"  Profiling Complete")
    print(f"{'=' * 60}")
    print(f"  Results: {json_path}")
    print(f"  Charts:  {out_dir}")

    # Print quick comparison table
    headless_agg = results.get("headless", {}).get("aggregate", {})
    dpg_agg = results.get("dearpygui_live", {}).get("aggregate", {})
    mat_agg = results.get("ui_coupling_materialize", {}).get("aggregate", {})

    if headless_agg:
        print(f"\n  {'Mode':<25} {'Loop Hz':>10} {'Sim/Wall':>10} {'Observe %':>10}")
        print(f"  {'-'*55}")
        for label, a in [("Headless", headless_agg), ("UI Materialize", mat_agg), ("DearPyGUI Live", dpg_agg)]:
            if a:
                obs_share = a.get("stage_share_pct", {}).get("observe", 0.0)
                print(f"  {label:<25} {a.get('loop_rate_hz', 0):>10.0f} "
                      f"{a.get('sim_seconds_per_wall_second', 0):>10.2f} "
                      f"{obs_share:>10.1f}")

    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

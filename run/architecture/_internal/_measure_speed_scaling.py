"""Speed-scale sweep and CPU timescale diagnosis.

Role in runtime architecture:
    Measures runtime metrics at varying optimization speed scales and
    diagnoses CPU-bound behaviour via wall/CPU/sim time ratios.
Key collaborators:
    - _profiler_utils.safe_mean, aggregate_dict_means, request_reset_and_wait
    - robot_grasp.ui.runtime.shared.SharedState
Invariants and safety constraints:
    - Expects a running PhysicsThread — caller manages thread lifecycle.
    - Resets the runtime between each scale point for clean measurements.
"""
from __future__ import annotations

import time

from _profiler_utils import (
    aggregate_dict_means,
    request_reset_and_wait,
    safe_mean,
)


def profile_speed_scale(
    state,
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

    request_reset_and_wait(state)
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
                effective_rates.append(
                    float(dbg.get("optimization_effective_sim_rate", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                efficiencies.append(
                    float(dbg.get("optimization_speed_efficiency", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                controller_strides.append(
                    float(dbg.get("controller_update_stride", 1.0) or 1.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                controller_rates.append(
                    float(dbg.get("controller_effective_rate_hz", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                controller_period_errors.append(
                    float(dbg.get("controller_period_error_pct", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
        time.sleep(max(0.001, poll_s))

    stage_avg_ms = aggregate_dict_means(
        [dict(w.get("stage_avg_ms", {}) or {}) for w in perf_windows]
    )
    stage_share_pct = aggregate_dict_means(
        [dict(w.get("stage_share_pct", {}) or {}) for w in perf_windows]
    )

    avg_loop_hz = safe_mean(
        [float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows]
    )
    avg_sim_per_wall = safe_mean(
        [float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows]
    )
    avg_compute_util = safe_mean(
        [float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows]
    )

    with state.lock:
        drop_count = int(getattr(state, "runtime_sample_drop_count", 0))
        backlog = int(len(getattr(state, "runtime_sample_queue", [])))

    return {
        "speed_scale": float(scale),
        "window_count": len(perf_windows),
        "avg_loop_hz": float(avg_loop_hz),
        "avg_sim_per_wall": float(avg_sim_per_wall),
        "avg_compute_util_pct": float(avg_compute_util),
        "avg_effective_sim_rate": float(safe_mean(effective_rates)),
        "avg_speed_efficiency": float(safe_mean(efficiencies)),
        "avg_controller_stride": float(safe_mean(controller_strides)),
        "avg_controller_rate_hz": float(safe_mean(controller_rates)),
        "avg_controller_period_err_pct": float(safe_mean(controller_period_errors)),
        "sample_queue_drop_count": int(drop_count),
        "sample_queue_backlog": int(backlog),
        "stage_avg_ms": stage_avg_ms,
        "stage_share_pct": stage_share_pct,
    }


def normalize_scale_payload(payload: dict) -> dict:
    """Add derived fields to a speed-scale measurement payload."""
    out = dict(payload)
    sim_per_wall = float(out.get("avg_sim_per_wall", 0.0) or 0.0)
    out.setdefault("avg_sim_seconds_per_wall_second", sim_per_wall)
    out.setdefault(
        "avg_wall_seconds_per_sim_second",
        (1.0 / max(1e-9, sim_per_wall)) if sim_per_wall > 0.0 else 0.0,
    )
    out.setdefault(
        "avg_compute_utilization_pct",
        float(out.get("avg_compute_util_pct", 0.0) or 0.0),
    )
    out.setdefault(
        "avg_optimization_effective_sim_rate",
        float(out.get("avg_effective_sim_rate", 0.0) or 0.0),
    )
    out.setdefault(
        "avg_controller_update_stride",
        float(out.get("avg_controller_stride", 1.0) or 1.0),
    )
    out.setdefault(
        "avg_controller_effective_rate_hz",
        float(out.get("avg_controller_rate_hz", 0.0) or 0.0),
    )
    out.setdefault(
        "avg_controller_period_error_pct",
        float(out.get("avg_controller_period_err_pct", 0.0) or 0.0),
    )

    backlog = float(out.get("sample_queue_backlog", 0.0) or 0.0)
    out.setdefault("avg_sample_queue_backlog", backlog)
    out.setdefault("max_sample_queue_backlog", backlog)
    out.setdefault(
        "sample_queue_drop_count",
        int(out.get("sample_queue_drop_count", 0) or 0),
    )

    if "top_bottlenecks" not in out:
        stage_share = dict(out.get("stage_share_pct", {}) or {})
        ranked = sorted(
            stage_share.items(), key=lambda item: float(item[1]), reverse=True
        )
        out["top_bottlenecks"] = [
            {"stage": str(stage), "share_pct": float(share)}
            for stage, share in ranked[:6]
        ]
    return out


def measure_cpu_at_scale(
    state,
    scale: float,
    warmup_s: float = 1.5,
    measure_s: float = 4.0,
) -> dict:
    """Measure CPU/wall/sim ratios at a given speed scale."""
    with state.lock:
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)

    request_reset_and_wait(state)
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
        "cpu_util_pct": round(
            100.0 * cpu_elapsed / max(1e-9, wall_elapsed), 2
        ),
        "loop_rate_hz": float(rp.get("loop_rate_hz", 0.0) or 0.0),
        "sleep_share_pct": float(rp.get("sleep_share_pct", 0.0) or 0.0),
    }

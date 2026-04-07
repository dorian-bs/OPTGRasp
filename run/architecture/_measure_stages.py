"""Stage-level physics loop timing collection and aggregation.

Role in runtime architecture:
    Collects per-stage execution time snapshots from the PhysicsThread
    via SharedState.debug_info["runtime_perf"] and aggregates them into
    mean/stdev/share statistics.
Key collaborators:
    - _profiler_utils.build_shared_state, wait_for_runtime
    - robot_grasp.ui.runtime.physics.PhysicsThread
Invariants and safety constraints:
    - Read-only measurement; does not alter runtime behaviour.
    - Snapshot polling is bounded by sample_s wall time.
"""
from __future__ import annotations

import time

from _profiler_utils import (
    build_shared_state,
    safe_mean,
    safe_stdev,
    wait_for_runtime,
)
from robot_grasp.ui.runtime.physics import PhysicsThread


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
    sensor_model_overrides: dict | None = None,
) -> list[dict]:
    """Run physics, collect runtime_perf snapshots."""
    state = build_shared_state(
        xml_rel,
        controller_type=controller_type,
        headless=headless,
        speed_scale=speed_scale,
        fidelity_profile=fidelity_profile,
        controller_rate_hz=controller_rate_hz,
        sensor_model_overrides=sensor_model_overrides,
    )
    thread = PhysicsThread(state)
    thread.daemon = True
    thread.start()

    try:
        wait_for_runtime(state)
        time.sleep(warmup_s)

        snapshots: list[dict] = []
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

    stage_means_ms: dict[str, float] = {}
    stage_stds_ms: dict[str, float] = {}
    for key in sorted(all_stage_keys):
        vals = [float(s.get("stage_avg_ms", {}).get(key, 0.0)) for s in snapshots]
        stage_means_ms[key] = safe_mean(vals)
        stage_stds_ms[key] = safe_stdev(vals)

    scalar_keys = [
        "loop_rate_hz",
        "avg_loop_ms",
        "sim_seconds_per_wall_second",
        "compute_utilization_pct",
        "sleep_share_pct",
    ]
    scalars: dict[str, float] = {}
    for sk in scalar_keys:
        vals = [float(s.get(sk, 0.0)) for s in snapshots]
        scalars[sk] = safe_mean(vals)

    stage_share_means: dict[str, float] = {}
    for key in sorted(all_stage_keys):
        vals = [float(s.get("stage_share_pct", {}).get(key, 0.0)) for s in snapshots]
        stage_share_means[key] = safe_mean(vals)

    return {
        "stage_means_ms": stage_means_ms,
        "stage_stds_ms": stage_stds_ms,
        "stage_share_pct": stage_share_means,
        **scalars,
    }

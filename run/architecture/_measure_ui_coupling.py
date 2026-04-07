"""UI-coupling and DearPyGUI live-window profiling.

Role in runtime architecture:
    Measures physics loop performance under various UI coupling conditions:
    headless, render-only, queue-drain, and queue-materialize.  Also
    implements DearPyGUI live profiling with the full dashboard stack.
Key collaborators:
    - _profiler_utils.build_shared_state, safe_mean, request_reset_and_wait
    - robot_grasp.ui.runtime.physics.PhysicsThread
    - robot_grasp.ui.runtime.shared.SharedState
Invariants and safety constraints:
    - UI workload thread is daemon and bounded by a stop event.
    - DearPyGUI profiling runs the render loop on the main thread.
"""
from __future__ import annotations

import threading
import time

from _profiler_utils import (
    build_shared_state,
    request_reset_and_wait,
    safe_mean,
    wait_for_runtime,
)
from _measure_stages import aggregate_stage_timings
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def _ui_materialize_from_sample(state, sample: dict) -> None:
    """Materialise a single runtime sample into SharedState plot buffers."""
    def _f(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    state.plot_data["time"].append(_f(sample.get("time")))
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


def _run_ui_workload(state, stop_event, mode, update_hz, stats):
    """Synthetic UI consumer that drains the runtime sample queue."""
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
    state,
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
            ui_defaults.canonical_optimization_fidelity_profile(
                fidelity_profile or "faithful"
            )
        )
        state.runtime_sample_drop_count = 0
        runtime_queue = getattr(state, "runtime_sample_queue", None)
        if runtime_queue is not None:
            runtime_queue.clear()

    request_reset_and_wait(state)

    stop_event = threading.Event()
    ui_stats: dict = {"iterations": 0, "drained_total": 0, "work_ms": []}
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

    sim_per_wall = safe_mean(
        [float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows]
    )
    loop_hz = safe_mean(
        [float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows]
    )
    compute_util = safe_mean(
        [float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows]
    )

    stage_share: dict[str, float] = {}
    if perf_windows:
        keys = sorted(
            {str(k) for w in perf_windows for k in dict(w.get("stage_share_pct", {}) or {}).keys()}
        )
        for key in keys:
            vals = [
                float(dict(w.get("stage_share_pct", {}) or {}).get(key, 0.0))
                for w in perf_windows
            ]
            stage_share[key] = safe_mean(vals)

    return {
        "variant": f"{'headless' if headless_no_render else 'render'}_{ui_mode}",
        "headless_no_render": bool(headless_no_render),
        "ui_mode": str(ui_mode),
        "avg_sim_per_wall": float(sim_per_wall),
        "avg_loop_hz": float(loop_hz),
        "avg_compute_util_pct": float(compute_util),
        "avg_queue_backlog": float(safe_mean(queue_backlogs)),
        "max_queue_backlog": float(max(queue_backlogs) if queue_backlogs else 0.0),
        "queue_drop_count": int(drop_count),
        "ui_iterations": int(ui_stats["iterations"]),
        "ui_drained_total": int(ui_stats["drained_total"]),
        "ui_avg_work_ms": float(safe_mean(ui_stats["work_ms"])),
        "ui_max_work_ms": float(max(ui_stats["work_ms"]) if ui_stats["work_ms"] else 0.0),
        "stage_share_pct": stage_share,
    }


def normalize_ui_payload(payload: dict, variant_name: str) -> dict:
    """Add derived fields to a UI-coupling measurement payload."""
    out = dict(payload)
    out["variant"] = str(variant_name)

    sim_per_wall = float(out.get("avg_sim_per_wall", 0.0) or 0.0)
    out.setdefault("avg_sim_seconds_per_wall_second", sim_per_wall)
    out.setdefault(
        "avg_compute_utilization_pct",
        float(out.get("avg_compute_util_pct", 0.0) or 0.0),
    )
    out.setdefault(
        "avg_sample_queue_backlog",
        float(out.get("avg_queue_backlog", 0.0) or 0.0),
    )
    out.setdefault(
        "max_sample_queue_backlog",
        float(out.get("max_queue_backlog", 0.0) or 0.0),
    )
    out.setdefault(
        "sample_queue_drop_count",
        int(out.get("queue_drop_count", 0) or 0),
    )
    return out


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
    """Run with a live DearPyGUI window and measure performance impact."""
    from robot_grasp.ui.dashboard import UIManager
    from robot_grasp.ui.runtime.shared import SharedState
    from robot_grasp.robotics.control.inference.actuator_limits import (
        infer_lift_target_bounds,
    )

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
            fidelity_profile
            or getattr(
                ui_defaults,
                "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE",
                "faithful",
            )
        )
    )
    state.controller_type = str(controller_type).upper()
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    try:
        state.load_plot_preferences()
        state.load_sensor_preferences()
    except Exception:
        pass

    from robot_grasp.ui.runtime.physics import PhysicsThread

    physics_worker = PhysicsThread(state)
    physics_worker.start()

    available_xmls = UIManager.discover_xmls()
    ui = UIManager(state, available_xmls)
    ui.build()

    perf_snapshots: list[dict] = []
    debug_snapshots: list[dict] = []
    poll_stop = threading.Event()

    def _poller():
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
                    debug_snapshots.append(
                        {
                            "sim_time_s": float(dbg.get("sim_time_s", 0.0) or 0.0),
                            "controller_stride": int(
                                dbg.get("controller_update_stride", 1) or 1
                            ),
                            "controller_rate_hz": float(
                                dbg.get("controller_effective_rate_hz", 0.0) or 0.0
                            ),
                            "opt_speed_eff": float(
                                dbg.get("optimization_speed_efficiency", 0.0) or 0.0
                            ),
                        }
                    )
            time.sleep(poll_s)

        with state.lock:
            state.mode = "quit"

    poller_thread = threading.Thread(target=_poller, daemon=True)
    poller_thread.start()

    try:
        ui.run()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        poll_stop.set()
        poller_thread.join(timeout=3.0)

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

"""Entrypoint and automation workflow for run.architecture.profile_runtime_ui_coupling.

Role in runtime architecture:
    Provides scriptable entrypoints for UI runtime, optimization, validation, and architecture tooling.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.robotics.control.inference.actuator_limits.infer_lift_target_bounds`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

import argparse
import json
import statistics
import threading
import time
from pathlib import Path

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def discover_xmls() -> list[str]:
    """Execute discover xmls."""
    xmls: list[str] = []
    for xml_path in ASSETS_DIR.rglob("*.xml"):
        rel_path = xml_path.relative_to(ASSETS_DIR).as_posix()
        if rel_path.startswith("mujoco_menagerie/") or rel_path.startswith("pincer/more_finger"):
            continue
        if rel_path.startswith("pincer/unused") or rel_path.startswith("robotiq_2f85"):
            continue
        if rel_path.startswith("validation"):
            continue
        xmls.append(rel_path)
    return sorted(xmls)


def _safe_mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.fmean(values))


def _wait_for_runtime(state: SharedState, timeout_s: float = 12.0) -> None:
    deadline = time.perf_counter() + float(timeout_s)
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            sim_time = float(dbg.get("sim_time_s", 0.0) or 0.0)
        if sim_time > 0.02:
            return
        time.sleep(0.05)
    raise RuntimeError("Physics runtime did not produce debug telemetry in time.")


def _request_reset_and_wait(state: SharedState, timeout_s: float = 12.0) -> None:
    with state.lock:
        state.reset_flag = True
        reset_event = getattr(state, "optimization_runtime_reset_event", None)
        if reset_event is not None:
            reset_event.clear()

    deadline = time.perf_counter() + float(timeout_s)
    while time.perf_counter() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return
        time.sleep(0.02)
    raise RuntimeError("Runtime reset did not complete within timeout.")


def _ui_materialize_from_sample(state: SharedState, sample: dict) -> None:
    def _to_float(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    t_now = _to_float(sample.get("time", 0.0), 0.0)
    state.plot_data["time"].append(t_now)
    state.plot_data["target_force"].append(_to_float(sample.get("target_force", 0.0), 0.0))
    state.plot_data["meas_force"].append(_to_float(sample.get("smart_force", 0.0), 0.0))
    state.plot_data["force_filtered"].append(_to_float(sample.get("smart_force", 0.0), 0.0))
    state.plot_data["force_raw_aggregate"].append(_to_float(sample.get("raw_smart_force", 0.0), 0.0))
    state.plot_data["force_raw_peak"].append(_to_float(sample.get("raw_peak_force", 0.0), 0.0))
    state.plot_data["force_ideal"].append(_to_float(sample.get("raw_ideal_force", 0.0), 0.0))
    state.plot_data["ctrl_error"].append(_to_float(sample.get("ctrl_error", 0.0), 0.0))
    state.plot_data["ctrl_total"].append(_to_float(sample.get("ctrl_total", 0.0), 0.0))
    state.plot_data["ctrl_p"].append(_to_float(sample.get("ctrl_p", 0.0), 0.0))
    state.plot_data["ctrl_i"].append(_to_float(sample.get("ctrl_i", 0.0), 0.0))
    state.plot_data["ctrl_d"].append(_to_float(sample.get("ctrl_d", 0.0), 0.0))

    tactile_raw_map = dict(sample.get("tactile_raw_map", {}) or {})
    tactile_noisy_map = dict(sample.get("tactile_noisy_map", {}) or {})
    tactile_force_map = dict(sample.get("tactile_force_map", {}) or {})
    torque_map = dict(sample.get("torque_map", {}) or {})

    for channel in list(getattr(state, "tactile_channels", [])):
        raw_buf = state.tactile_data.get(channel)
        if raw_buf is not None:
            raw_buf.append(_to_float(tactile_raw_map.get(channel, 0.0), 0.0))
        noisy_buf = state.tactile_data_noisy.get(channel)
        if noisy_buf is not None:
            noisy_buf.append(_to_float(tactile_noisy_map.get(channel, 0.0), 0.0))
        force_buf = state.tactile_force_data.get(channel)
        if force_buf is not None:
            force_buf.append(_to_float(tactile_force_map.get(channel, 0.0), 0.0))

    for channel in list(getattr(state, "torque_channels", [])):
        torque_buf = state.torque_data.get(channel)
        if torque_buf is not None:
            torque_buf.append(_to_float(torque_map.get(channel, 0.0), 0.0))


def _ui_materialize_lock_snapshot(state: SharedState) -> None:
    _ = list(state.plot_data["time"])
    _ = list(state.plot_data["target_force"])
    _ = list(state.plot_data["force_filtered"])
    _ = list(state.plot_data["force_raw_aggregate"])
    _ = list(state.plot_data["force_raw_peak"])
    _ = list(state.plot_data["force_ideal"])
    _ = list(state.plot_data["ctrl_error"])
    _ = list(state.plot_data["ctrl_total"])

    for buf in dict(getattr(state, "tactile_data", {}) or {}).values():
        _ = list(buf)
    for buf in dict(getattr(state, "tactile_data_noisy", {}) or {}).values():
        _ = list(buf)
    for buf in dict(getattr(state, "tactile_force_data", {}) or {}).values():
        _ = list(buf)
    for buf in dict(getattr(state, "torque_data", {}) or {}).values():
        _ = list(buf)


def _run_ui_workload(
    state: SharedState,
    stop_event: threading.Event,
    mode: str,
    update_hz: float,
    stats: dict,
) -> None:
    period_s = float(1.0 / max(1e-3, float(update_hz)))
    while not stop_event.is_set():
        loop_t0 = time.perf_counter()
        drained = 0

        with state.lock:
            queue = getattr(state, "runtime_sample_queue", None)
            if queue is not None and mode in {"drain", "materialize"}:
                while queue:
                    sample = queue.popleft()
                    if isinstance(sample, dict):
                        _ui_materialize_from_sample(state, sample)
                    drained += 1

            if mode == "materialize":
                _ui_materialize_lock_snapshot(state)

        elapsed_ms = 1000.0 * (time.perf_counter() - loop_t0)
        stats["iterations"] += 1
        stats["drained_total"] += int(drained)
        stats["work_ms"].append(float(elapsed_ms))

        sleep_s = period_s - (time.perf_counter() - loop_t0)
        if sleep_s > 1e-6:
            time.sleep(sleep_s)


def _sample_variant(
    state: SharedState,
    *,
    scale: float,
    fidelity_profile: str,
    headless_no_render: bool,
    ui_mode: str,
    ui_update_hz: float,
    warmup_wall_s: float,
    sample_wall_s: float,
    poll_s: float,
) -> dict:
    with state.lock:
        state.headless_no_render = bool(headless_no_render)
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(str(fidelity_profile or "faithful"))
        )
        state.runtime_sample_drop_count = 0
        runtime_queue = getattr(state, "runtime_sample_queue", None)
        if runtime_queue is not None:
            runtime_queue.clear()

    _request_reset_and_wait(state)

    stop_event = threading.Event()
    ui_stats = {
        "iterations": 0,
        "drained_total": 0,
        "work_ms": [],
    }
    ui_thread = None
    if ui_mode in {"drain", "materialize"}:
        ui_thread = threading.Thread(
            target=_run_ui_workload,
            args=(state, stop_event, str(ui_mode), float(ui_update_hz), ui_stats),
            daemon=True,
            name=f"UICouplingWorkload[{ui_mode}]",
        )
        ui_thread.start()

    warmup_deadline = time.perf_counter() + float(max(0.1, warmup_wall_s))
    while time.perf_counter() < warmup_deadline:
        time.sleep(float(max(0.001, poll_s)))

    sample_deadline = time.perf_counter() + float(max(0.25, sample_wall_s))
    perf_windows = []
    queue_backlogs = []

    while time.perf_counter() < sample_deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            runtime_perf = dict(dbg.get("runtime_perf", {}) or {})
            if runtime_perf:
                perf_windows.append(runtime_perf)
            runtime_queue = getattr(state, "runtime_sample_queue", None)
            if runtime_queue is not None:
                queue_backlogs.append(float(len(runtime_queue)))
        time.sleep(float(max(0.001, poll_s)))

    stop_event.set()
    if ui_thread is not None:
        ui_thread.join(timeout=2.0)

    with state.lock:
        drop_count = int(getattr(state, "runtime_sample_drop_count", 0))
        final_backlog = int(len(getattr(state, "runtime_sample_queue", [])))

    sim_per_wall = _safe_mean([float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows])
    loop_hz = _safe_mean([float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows])
    compute_util_pct = _safe_mean([float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows])
    sleep_share_pct = _safe_mean([float(w.get("sleep_share_pct", 0.0) or 0.0) for w in perf_windows])

    stage_share = {}
    if perf_windows:
        keys = sorted({str(k) for w in perf_windows for k in dict(w.get("stage_share_pct", {}) or {}).keys()})
        for key in keys:
            vals = []
            for w in perf_windows:
                try:
                    vals.append(float(dict(w.get("stage_share_pct", {}) or {}).get(key, 0.0)))
                except (TypeError, ValueError):
                    continue
            stage_share[key] = _safe_mean(vals)

    return {
        "headless_no_render": bool(headless_no_render),
        "ui_mode": str(ui_mode),
        "ui_update_hz": float(ui_update_hz),
        "window_count": int(len(perf_windows)),
        "avg_sim_seconds_per_wall_second": float(sim_per_wall),
        "avg_loop_hz": float(loop_hz),
        "avg_compute_utilization_pct": float(compute_util_pct),
        "avg_sleep_share_pct": float(sleep_share_pct),
        "avg_sample_queue_backlog": float(_safe_mean(queue_backlogs)),
        "max_sample_queue_backlog": float(max(queue_backlogs) if queue_backlogs else 0.0),
        "final_sample_queue_backlog": int(final_backlog),
        "sample_queue_drop_count": int(drop_count),
        "ui_iterations": int(ui_stats["iterations"]),
        "ui_drained_total": int(ui_stats["drained_total"]),
        "ui_avg_work_ms": float(_safe_mean(ui_stats["work_ms"])),
        "ui_max_work_ms": float(max(ui_stats["work_ms"]) if ui_stats["work_ms"] else 0.0),
        "stage_share_pct": stage_share,
    }


def parse_args() -> argparse.Namespace:
    """Parse args."""
    parser = argparse.ArgumentParser(description="Profile runtime sensitivity to UI/render coupling.")
    parser.add_argument("--xml", type=str, default="", help="XML relative path under data/assets.")
    parser.add_argument("--scale", type=float, default=15.0, help="Optimization speed scale.")
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default=str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")),
        help="Optimization fidelity profile: faithful, balanced, throughput.",
    )
    parser.add_argument(
        "--controller-type",
        type=str,
        default="MPC",
        help="Controller type override (PID or MPC).",
    )
    parser.add_argument(
        "--controller-rate-hz",
        type=float,
        default=50.0,
        help="Controller sampling-rate override in Hz.",
    )
    parser.add_argument("--warmup-wall-s", type=float, default=1.2)
    parser.add_argument("--sample-wall-s", type=float, default=4.0)
    parser.add_argument("--poll-s", type=float, default=0.05)
    parser.add_argument("--ui-update-hz", type=float, default=60.0)
    parser.add_argument(
        "--output",
        type=str,
        default="data/plots/model_validation_reports/runtime_ui_coupling_profile_2026_04_03.json",
        help="Output JSON path.",
    )
    return parser.parse_args()


def main() -> int:
    """Run the module entrypoint."""
    args = parse_args()

    xml_candidates = discover_xmls()
    if not xml_candidates:
        raise RuntimeError("No XML files discovered under data/assets.")

    xml_rel = str(args.xml or xml_candidates[0]).strip()
    if xml_rel not in xml_candidates:
        raise ValueError(f"Unknown XML '{xml_rel}'.")

    state = SharedState()
    state.mode = "run"
    state.xml_file = xml_rel
    state.scenario_id = "manual_hold"
    state.target_force = 1.0
    state.position_target = 0.0
    state.lift_target = 0.0

    ctrl_type = str(args.controller_type or "MPC").strip().upper()
    if ctrl_type not in {"PID", "MPC"}:
        raise ValueError("--controller-type must be PID or MPC")
    state.controller_type = ctrl_type

    ctrl_rate = float(args.controller_rate_hz or 0.0)
    if ctrl_rate > 0.0:
        clipped_rate = float(
            max(
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, ctrl_rate),
            )
        )
        state.controller_sampling_rate_hz = clipped_rate
        if ctrl_type == "MPC":
            state.mpc_controller_sampling_rate_hz = clipped_rate
        else:
            state.pid_controller_sampling_rate_hz = clipped_rate

    state.optimization_fidelity_profile = str(
        ui_defaults.canonical_optimization_fidelity_profile(str(args.fidelity_profile or "faithful"))
    )
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    worker = PhysicsThread(state)
    worker.start()
    _wait_for_runtime(state)

    variants = [
        {"name": "physics_headless_no_render", "headless_no_render": True, "ui_mode": "none"},
        {"name": "render_no_ui_consumer", "headless_no_render": False, "ui_mode": "none"},
        {"name": "render_ui_drain_only", "headless_no_render": False, "ui_mode": "drain"},
        {"name": "render_ui_drain_and_materialize", "headless_no_render": False, "ui_mode": "materialize"},
    ]

    results = []
    for variant in variants:
        payload = _sample_variant(
            state,
            scale=float(args.scale),
            fidelity_profile=str(args.fidelity_profile),
            headless_no_render=bool(variant["headless_no_render"]),
            ui_mode=str(variant["ui_mode"]),
            ui_update_hz=float(args.ui_update_hz),
            warmup_wall_s=float(args.warmup_wall_s),
            sample_wall_s=float(args.sample_wall_s),
            poll_s=float(args.poll_s),
        )
        payload["variant"] = str(variant["name"])
        results.append(payload)
        print(
            f"[ui-coupling] variant={payload['variant']} "
            f"sim/wall={payload['avg_sim_seconds_per_wall_second']:.2f} "
            f"queue_drop={payload['sample_queue_drop_count']} "
            f"ui_work_ms={payload['ui_avg_work_ms']:.3f}"
        )

    out = {
        "created_at_epoch_s": float(time.time()),
        "xml": str(xml_rel),
        "controller_type": str(ctrl_type),
        "controller_rate_hz": float(state.controller_sampling_rate_hz),
        "speed_scale": float(args.scale),
        "fidelity_profile": str(state.optimization_fidelity_profile),
        "results": results,
    }

    output_path = Path(str(args.output)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print(f"[ui-coupling] wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

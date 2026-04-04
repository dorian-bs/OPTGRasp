"""Entrypoint and automation workflow for run.architecture.profile_runtime_pipeline.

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


def _aggregate_dict_means(dicts: list[dict]) -> dict:
    keys = sorted({str(k) for item in dicts for k in dict(item or {}).keys()})
    out = {}
    for key in keys:
        vals = []
        for item in dicts:
            try:
                vals.append(float(dict(item or {}).get(key, 0.0)))
            except (TypeError, ValueError):
                continue
        out[key] = _safe_mean(vals)
    return out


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


def profile_scale(
    state: SharedState,
    scale: float,
    warmup_wall_s: float,
    sample_wall_s: float,
    poll_s: float,
) -> dict:
    """Execute profile scale."""
    with state.lock:
        state.mode = "run"
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(
                getattr(state, "optimization_fidelity_profile", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful"))
            )
        )
        state.runtime_sample_drop_count = 0
        runtime_queue = getattr(state, "runtime_sample_queue", None)
        if runtime_queue is not None:
            runtime_queue.clear()

    _request_reset_and_wait(state)

    warmup_deadline = time.perf_counter() + float(max(0.1, warmup_wall_s))
    while time.perf_counter() < warmup_deadline:
        time.sleep(float(max(0.001, poll_s)))

    sample_deadline = time.perf_counter() + float(max(0.25, sample_wall_s))
    perf_windows: list[dict] = []
    effective_rates: list[float] = []
    efficiencies: list[float] = []
    runtime_efficiency_pcts: list[float] = []
    runtime_wall_per_sim_seconds: list[float] = []
    controller_strides: list[float] = []
    controller_effective_rates_hz: list[float] = []
    controller_last_dts_s: list[float] = []
    controller_lag_ratios: list[float] = []
    controller_period_error_pcts: list[float] = []
    controller_period_quality_pcts: list[float] = []
    controller_updates_per_wall_second: list[float] = []
    mujoco_sim_dts_s: list[float] = []
    mujoco_control_steps: list[float] = []
    mujoco_batch_dts_s: list[float] = []
    mujoco_batches_per_wall_second: list[float] = []
    mujoco_substeps_per_wall_second: list[float] = []

    while time.perf_counter() < sample_deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            runtime_perf = dict(dbg.get("runtime_perf", {}) or {})
            if runtime_perf:
                perf_windows.append(runtime_perf)

            try:
                effective_rates.append(float(dbg.get("optimization_effective_sim_rate", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                efficiencies.append(float(dbg.get("optimization_speed_efficiency", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                runtime_efficiency_pcts.append(float(dbg.get("runtime_speed_efficiency_pct", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                runtime_wall_per_sim_seconds.append(
                    float(dbg.get("runtime_effective_wall_seconds_per_sim_second", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                controller_strides.append(float(dbg.get("controller_update_stride", 1.0) or 1.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_effective_rates_hz.append(float(dbg.get("controller_effective_rate_hz", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_last_dts_s.append(float(dbg.get("controller_last_dt_s", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_lag_ratios.append(float(dbg.get("controller_update_lag_ratio", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_period_error_pcts.append(float(dbg.get("controller_period_error_pct", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_period_quality_pcts.append(float(dbg.get("controller_period_quality_pct", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                controller_updates_per_wall_second.append(
                    float(dbg.get("controller_updates_per_wall_second_est", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                mujoco_sim_dts_s.append(float(dbg.get("mujoco_sim_dt_s", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                mujoco_control_steps.append(float(dbg.get("mujoco_control_steps_per_batch", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                mujoco_batch_dts_s.append(float(dbg.get("mujoco_batch_dt_s", 0.0) or 0.0))
            except (TypeError, ValueError):
                pass
            try:
                mujoco_batches_per_wall_second.append(
                    float(dbg.get("mujoco_batches_per_wall_second_est", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                mujoco_substeps_per_wall_second.append(
                    float(dbg.get("mujoco_substeps_per_wall_second_est", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
        time.sleep(float(max(0.001, poll_s)))

    stage_avg_ms = _aggregate_dict_means([dict(w.get("stage_avg_ms", {}) or {}) for w in perf_windows])
    stage_share_pct = _aggregate_dict_means([dict(w.get("stage_share_pct", {}) or {}) for w in perf_windows])

    avg_loop_hz = _safe_mean([float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows])
    avg_loop_ms = _safe_mean([float(w.get("avg_loop_ms", 0.0) or 0.0) for w in perf_windows])
    avg_sim_per_wall = _safe_mean(
        [float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows]
    )
    avg_wall_per_sim = _safe_mean(
        [float(w.get("wall_seconds_per_sim_second", 0.0) or 0.0) for w in perf_windows]
    )
    avg_compute_util_pct = _safe_mean(
        [float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows]
    )
    avg_sleep_share_pct = _safe_mean(
        [float(w.get("sleep_share_pct", 0.0) or 0.0) for w in perf_windows]
    )
    avg_backlog = _safe_mean([float(w.get("sample_queue_backlog", 0.0) or 0.0) for w in perf_windows])
    max_backlog = 0.0
    if perf_windows:
        max_backlog = float(max(float(w.get("sample_queue_backlog", 0.0) or 0.0) for w in perf_windows))

    drop_count = 0
    with state.lock:
        drop_count = int(getattr(state, "runtime_sample_drop_count", 0))

    bottlenecks = sorted(
        stage_share_pct.items(),
        key=lambda item: float(item[1]),
        reverse=True,
    )

    return {
        "speed_scale": float(scale),
        "window_count": int(len(perf_windows)),
        "avg_loop_hz": float(avg_loop_hz),
        "avg_loop_ms": float(avg_loop_ms),
        "avg_sim_seconds_per_wall_second": float(avg_sim_per_wall),
        "avg_wall_seconds_per_sim_second": float(avg_wall_per_sim),
        "avg_compute_utilization_pct": float(avg_compute_util_pct),
        "avg_sleep_share_pct": float(avg_sleep_share_pct),
        "avg_optimization_effective_sim_rate": float(_safe_mean(effective_rates)),
        "avg_speed_efficiency": float(_safe_mean(efficiencies)),
        "avg_runtime_speed_efficiency_pct": float(_safe_mean(runtime_efficiency_pcts)),
        "avg_runtime_wall_seconds_per_sim_second": float(_safe_mean(runtime_wall_per_sim_seconds)),
        "avg_controller_update_stride": float(_safe_mean(controller_strides)),
        "max_controller_update_stride": float(max(controller_strides)) if controller_strides else 0.0,
        "avg_controller_effective_rate_hz": float(_safe_mean(controller_effective_rates_hz)),
        "avg_controller_last_dt_s": float(_safe_mean(controller_last_dts_s)),
        "avg_controller_update_lag_ratio": float(_safe_mean(controller_lag_ratios)),
        "avg_controller_period_error_pct": float(_safe_mean(controller_period_error_pcts)),
        "avg_controller_period_quality_pct": float(_safe_mean(controller_period_quality_pcts)),
        "avg_controller_updates_per_wall_second_est": float(_safe_mean(controller_updates_per_wall_second)),
        "avg_mujoco_sim_dt_s": float(_safe_mean(mujoco_sim_dts_s)),
        "avg_mujoco_control_steps_per_batch": float(_safe_mean(mujoco_control_steps)),
        "avg_mujoco_batch_dt_s": float(_safe_mean(mujoco_batch_dts_s)),
        "avg_mujoco_batches_per_wall_second_est": float(_safe_mean(mujoco_batches_per_wall_second)),
        "avg_mujoco_substeps_per_wall_second_est": float(_safe_mean(mujoco_substeps_per_wall_second)),
        "avg_sample_queue_backlog": float(avg_backlog),
        "max_sample_queue_backlog": float(max_backlog),
        "sample_queue_drop_count": int(drop_count),
        "stage_avg_ms": stage_avg_ms,
        "stage_share_pct": stage_share_pct,
        "top_bottlenecks": [
            {"stage": str(stage), "share_pct": float(share)}
            for stage, share in bottlenecks[:6]
        ],
    }


def build_report(results: list[dict]) -> dict:
    """Build report."""
    return {
        "created_at_epoch_s": float(time.time()),
        "results": list(results),
    }


def parse_args() -> argparse.Namespace:
    """Parse args."""
    parser = argparse.ArgumentParser(description="Profile runtime loop performance across speed scales.")
    parser.add_argument("--xml", type=str, default="", help="XML relative path under data/assets.")
    parser.add_argument(
        "--controller-type",
        type=str,
        default="",
        help="Optional controller type override (PID or MPC).",
    )
    parser.add_argument(
        "--controller-rate-hz",
        type=float,
        default=0.0,
        help="Optional controller sampling-rate override in Hz.",
    )
    parser.add_argument(
        "--scales",
        type=str,
        default="1,2,4,8,12,15",
        help="Comma-separated optimization speed scales.",
    )
    parser.add_argument("--warmup-wall-s", type=float, default=1.2)
    parser.add_argument("--sample-wall-s", type=float, default=3.5)
    parser.add_argument("--poll-s", type=float, default=0.05)
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default=str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")),
        help="Optimization runtime fidelity profile: faithful, balanced, throughput.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03.json",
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

    scales = []
    for token in str(args.scales).split(","):
        token = str(token).strip()
        if not token:
            continue
        scales.append(float(token))
    if not scales:
        raise ValueError("No speed scales provided.")

    state = SharedState()
    state.headless_no_render = True
    state.mode = "run"
    state.xml_file = xml_rel
    state.scenario_id = "manual_hold"
    state.target_force = 1.0
    state.position_target = 0.0
    state.lift_target = 0.0
    state.optimization_fidelity_profile = str(
        ui_defaults.canonical_optimization_fidelity_profile(str(args.fidelity_profile or ""))
    )
    ctrl_type_override = str(args.controller_type or "").strip().upper()
    if ctrl_type_override in {"PID", "MPC"}:
        state.controller_type = ctrl_type_override

    ctrl_rate_override = float(args.controller_rate_hz or 0.0)
    if ctrl_rate_override > 0.0:
        clipped_rate = float(
            max(
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, ctrl_rate_override),
            )
        )
        state.controller_sampling_rate_hz = float(clipped_rate)
        if str(state.controller_type).upper() == "MPC":
            state.mpc_controller_sampling_rate_hz = float(clipped_rate)
        else:
            state.pid_controller_sampling_rate_hz = float(clipped_rate)

    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    worker = PhysicsThread(state)
    worker.start()
    _wait_for_runtime(state)

    results = []
    for scale in scales:
        result = profile_scale(
            state,
            scale=float(scale),
            warmup_wall_s=float(args.warmup_wall_s),
            sample_wall_s=float(args.sample_wall_s),
            poll_s=float(args.poll_s),
        )
        results.append(result)
        print(
            f"[runtime-profile] scale={result['speed_scale']:.2f} "
            f"loop_hz={result['avg_loop_hz']:.2f} "
            f"sim/wall={result['avg_sim_seconds_per_wall_second']:.2f} "
            f"eff={result['avg_speed_efficiency']:.3f} "
            f"ctrl_err={result['avg_controller_period_error_pct']:.2f}%"
        )

    payload = build_report(results)
    output_path = Path(str(args.output)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"[runtime-profile] wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Entrypoint and automation workflow for run.architecture.profile_mpc_rate_horizon_speed.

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


def _safe_corr(xs: list[float], ys: list[float]) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        return 0.0
    x_mean = _safe_mean(xs)
    y_mean = _safe_mean(ys)
    num = 0.0
    den_x = 0.0
    den_y = 0.0
    for x, y in zip(xs, ys):
        dx = float(x) - x_mean
        dy = float(y) - y_mean
        num += dx * dy
        den_x += dx * dx
        den_y += dy * dy
    if den_x <= 1e-12 or den_y <= 1e-12:
        return 0.0
    return float(num / ((den_x ** 0.5) * (den_y ** 0.5)))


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


def _parse_csv_floats(csv_text: str) -> list[float]:
    out: list[float] = []
    for token in str(csv_text or "").split(","):
        token = str(token).strip()
        if not token:
            continue
        out.append(float(token))
    return out


def _parse_csv_ints(csv_text: str) -> list[int]:
    out: list[int] = []
    for token in str(csv_text or "").split(","):
        token = str(token).strip()
        if not token:
            continue
        out.append(int(float(token)))
    return out


def sample_combination(
    state: SharedState,
    *,
    controller_rate_hz: float,
    mpc_horizon: int,
    speed_scale: float,
    fidelity_profile: str,
    warmup_wall_s: float,
    sample_wall_s: float,
    poll_s: float,
    headless_no_render: bool,
) -> dict:
    """Execute sample combination."""
    with state.lock:
        state.mode = "run"
        state.headless_no_render = bool(headless_no_render)
        state.controller_type = "MPC"
        state.controller_sampling_rate_hz = float(controller_rate_hz)
        state.mpc_controller_sampling_rate_hz = float(controller_rate_hz)
        state.mpc_horizon = int(mpc_horizon)
        state.optimization_running = True
        state.optimization_speed_scale = float(speed_scale)
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(str(fidelity_profile or "faithful"))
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
    debug_samples: list[dict] = []

    while time.perf_counter() < sample_deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            runtime_perf = dict(dbg.get("runtime_perf", {}) or {})
            if runtime_perf:
                perf_windows.append(runtime_perf)
            if dbg:
                debug_samples.append(dbg)
        time.sleep(float(max(0.001, poll_s)))

    stage_avg_ms = _aggregate_dict_means([dict(w.get("stage_avg_ms", {}) or {}) for w in perf_windows])
    stage_share_pct = _aggregate_dict_means([dict(w.get("stage_share_pct", {}) or {}) for w in perf_windows])

    avg_sim_per_wall = _safe_mean(
        [float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows]
    )
    avg_loop_hz = _safe_mean([float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows])
    avg_compute_util_pct = _safe_mean(
        [float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows]
    )

    avg_runtime_efficiency_pct = _safe_mean(
        [float(d.get("runtime_speed_efficiency_pct", 0.0) or 0.0) for d in debug_samples]
    )
    avg_controller_effective_rate_hz = _safe_mean(
        [float(d.get("controller_effective_rate_hz", 0.0) or 0.0) for d in debug_samples]
    )
    avg_controller_stride = _safe_mean(
        [float(d.get("controller_update_stride", 1.0) or 1.0) for d in debug_samples]
    )
    avg_controller_last_dt_s = _safe_mean(
        [float(d.get("controller_last_dt_s", 0.0) or 0.0) for d in debug_samples]
    )

    horizon_active_vals = []
    for d in debug_samples:
        try:
            horizon_active_vals.append(float(d.get("mpc_horizon_active", 0.0) or 0.0))
        except (TypeError, ValueError):
            continue
    avg_mpc_horizon_active = _safe_mean(horizon_active_vals)

    with state.lock:
        drop_count = int(getattr(state, "runtime_sample_drop_count", 0))

    return {
        "controller_rate_hz": float(controller_rate_hz),
        "mpc_horizon": int(mpc_horizon),
        "speed_scale": float(speed_scale),
        "fidelity_profile": str(ui_defaults.canonical_optimization_fidelity_profile(str(fidelity_profile))),
        "window_count": int(len(perf_windows)),
        "avg_sim_seconds_per_wall_second": float(avg_sim_per_wall),
        "avg_loop_hz": float(avg_loop_hz),
        "avg_compute_utilization_pct": float(avg_compute_util_pct),
        "avg_runtime_speed_efficiency_pct": float(avg_runtime_efficiency_pct),
        "avg_controller_effective_rate_hz": float(avg_controller_effective_rate_hz),
        "avg_controller_update_stride": float(avg_controller_stride),
        "avg_controller_last_dt_s": float(avg_controller_last_dt_s),
        "avg_mpc_horizon_active": float(avg_mpc_horizon_active),
        "avg_controller_advance_ms": float(stage_avg_ms.get("controller_advance", 0.0) or 0.0),
        "avg_observe_ms": float(stage_avg_ms.get("observe", 0.0) or 0.0),
        "avg_env_step_ms": float(stage_avg_ms.get("env_step", 0.0) or 0.0),
        "controller_advance_share_pct": float(stage_share_pct.get("controller_advance", 0.0) or 0.0),
        "observe_share_pct": float(stage_share_pct.get("observe", 0.0) or 0.0),
        "render_share_pct": float(stage_share_pct.get("render", 0.0) or 0.0),
        "sample_queue_drop_count": int(drop_count),
        "horizon_rate_product": float(controller_rate_hz * max(1, int(mpc_horizon))),
        "horizon_rate_per_scale": float(
            (controller_rate_hz * max(1, int(mpc_horizon))) / max(1e-9, float(speed_scale))
        ),
        "stage_avg_ms": stage_avg_ms,
        "stage_share_pct": stage_share_pct,
    }


def build_interaction_summary(results: list[dict]) -> dict:
    """Build interaction summary."""
    by_scale: dict[str, dict] = {}
    scales = sorted({float(r.get("speed_scale", 0.0) or 0.0) for r in results})

    global_x = [float(r.get("horizon_rate_product", 0.0) or 0.0) for r in results]
    global_y = [float(r.get("avg_controller_advance_ms", 0.0) or 0.0) for r in results]

    for scale in scales:
        rows = [r for r in results if abs(float(r.get("speed_scale", 0.0) or 0.0) - scale) <= 1e-9]
        if not rows:
            continue
        x_vals = [float(r.get("horizon_rate_product", 0.0) or 0.0) for r in rows]
        y_vals = [float(r.get("avg_controller_advance_ms", 0.0) or 0.0) for r in rows]
        sim_vals = [float(r.get("avg_sim_seconds_per_wall_second", 0.0) or 0.0) for r in rows]
        eff_vals = [float(r.get("avg_runtime_speed_efficiency_pct", 0.0) or 0.0) for r in rows]

        best = max(rows, key=lambda r: float(r.get("avg_sim_seconds_per_wall_second", 0.0) or 0.0))
        by_scale[str(scale)] = {
            "corr_horizon_rate_vs_controller_advance_ms": float(_safe_corr(x_vals, y_vals)),
            "avg_sim_seconds_per_wall_second": float(_safe_mean(sim_vals)),
            "avg_runtime_speed_efficiency_pct": float(_safe_mean(eff_vals)),
            "best_sim_seconds_per_wall_second": float(best.get("avg_sim_seconds_per_wall_second", 0.0) or 0.0),
            "best_controller_rate_hz": float(best.get("controller_rate_hz", 0.0) or 0.0),
            "best_mpc_horizon": int(best.get("mpc_horizon", 0) or 0),
        }

    return {
        "global_corr_horizon_rate_vs_controller_advance_ms": float(_safe_corr(global_x, global_y)),
        "global_avg_sim_seconds_per_wall_second": float(
            _safe_mean([float(r.get("avg_sim_seconds_per_wall_second", 0.0) or 0.0) for r in results])
        ),
        "global_avg_runtime_speed_efficiency_pct": float(
            _safe_mean([float(r.get("avg_runtime_speed_efficiency_pct", 0.0) or 0.0) for r in results])
        ),
        "by_speed_scale": by_scale,
    }


def parse_args() -> argparse.Namespace:
    """Parse args."""
    parser = argparse.ArgumentParser(
        description="Profile MPC sampling-rate and horizon interaction with speed-scale throughput."
    )
    parser.add_argument("--xml", type=str, default="", help="XML relative path under data/assets.")
    parser.add_argument(
        "--controller-rates-hz",
        type=str,
        default="25,50,75",
        help="Comma-separated MPC controller sampling rates (Hz).",
    )
    parser.add_argument(
        "--mpc-horizons",
        type=str,
        default="6,12,24,40",
        help="Comma-separated MPC horizon lengths.",
    )
    parser.add_argument(
        "--scales",
        type=str,
        default="4,8,12,15,20",
        help="Comma-separated optimization speed scales.",
    )
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default=str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")),
        help="Optimization runtime fidelity profile: faithful, balanced, throughput.",
    )
    parser.add_argument(
        "--headless-no-render",
        action="store_true",
        help="Run profiling with rendering disabled (recommended for controller cost isolation).",
    )
    parser.add_argument("--warmup-wall-s", type=float, default=0.5)
    parser.add_argument("--sample-wall-s", type=float, default=1.2)
    parser.add_argument("--poll-s", type=float, default=0.05)
    parser.add_argument(
        "--output",
        type=str,
        default="data/plots/model_validation_reports/runtime_mpc_rate_horizon_speed_profile_2026_04_04.json",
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

    controller_rates_hz = _parse_csv_floats(str(args.controller_rates_hz))
    mpc_horizons = _parse_csv_ints(str(args.mpc_horizons))
    scales = _parse_csv_floats(str(args.scales))

    if not controller_rates_hz:
        raise ValueError("No controller rates provided.")
    if not mpc_horizons:
        raise ValueError("No MPC horizons provided.")
    if not scales:
        raise ValueError("No speed scales provided.")

    state = SharedState()
    state.mode = "run"
    state.xml_file = xml_rel
    state.scenario_id = "manual_hold"
    state.target_force = 1.0
    state.position_target = 0.0
    state.lift_target = 0.0
    state.controller_type = "MPC"
    state.optimization_fidelity_profile = str(
        ui_defaults.canonical_optimization_fidelity_profile(str(args.fidelity_profile or ""))
    )
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    worker = PhysicsThread(state)
    worker.start()
    _wait_for_runtime(state)

    results = []
    total = len(controller_rates_hz) * len(mpc_horizons) * len(scales)
    idx = 0
    for rate_hz in controller_rates_hz:
        for horizon in mpc_horizons:
            for scale in scales:
                idx += 1
                result = sample_combination(
                    state,
                    controller_rate_hz=float(rate_hz),
                    mpc_horizon=int(horizon),
                    speed_scale=float(scale),
                    fidelity_profile=str(args.fidelity_profile),
                    warmup_wall_s=float(args.warmup_wall_s),
                    sample_wall_s=float(args.sample_wall_s),
                    poll_s=float(args.poll_s),
                    headless_no_render=bool(args.headless_no_render),
                )
                results.append(result)
                print(
                    f"[mpc-grid] {idx}/{total} rate={rate_hz:.1f}Hz horizon={horizon:d} scale={scale:.1f} "
                    f"sim/wall={result['avg_sim_seconds_per_wall_second']:.2f} "
                    f"ctrl_ms={result['avg_controller_advance_ms']:.2f}"
                )

    report = {
        "created_at_epoch_s": float(time.time()),
        "xml": str(xml_rel),
        "controller_type": "MPC",
        "fidelity_profile": str(
            ui_defaults.canonical_optimization_fidelity_profile(str(args.fidelity_profile or "faithful"))
        ),
        "headless_no_render": bool(args.headless_no_render),
        "controller_rates_hz": [float(v) for v in controller_rates_hz],
        "mpc_horizons": [int(v) for v in mpc_horizons],
        "speed_scales": [float(v) for v in scales],
        "results": results,
        "interaction_summary": build_interaction_summary(results),
    }

    output_path = Path(str(args.output)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"[mpc-grid] wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

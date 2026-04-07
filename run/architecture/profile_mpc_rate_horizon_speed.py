"""Profile MPC sampling-rate and horizon interaction with speed-scale throughput.

Usage:
    python run/architecture/profile_mpc_rate_horizon_speed.py [--xml XML] [--controller-rates-hz HZ]

Role in runtime architecture:
    Profiles MPC controller performance across combinations of sampling rates,
    horizon lengths, and speed scales to identify optimal configurations.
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
import sys
import time
from pathlib import Path

# ── Ensure _profiler_utils is importable ───────────────────────────────────
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))

from _profiler_utils import (
    safe_mean,
    safe_corr,
    aggregate_dict_means,
    wait_for_runtime,
    request_reset_and_wait,
    discover_xmls,
    parse_csv_floats,
    parse_csv_ints,
)
from robot_grasp.config.paths import ASSETS_DIR, ensure_dirs
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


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

    request_reset_and_wait(state)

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

    stage_avg_ms = aggregate_dict_means([dict(w.get("stage_avg_ms", {}) or {}) for w in perf_windows])
    stage_share_pct = aggregate_dict_means([dict(w.get("stage_share_pct", {}) or {}) for w in perf_windows])

    avg_sim_per_wall = safe_mean(
        [float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows]
    )
    avg_loop_hz = safe_mean([float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows])
    avg_compute_util_pct = safe_mean(
        [float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows]
    )

    avg_runtime_efficiency_pct = safe_mean(
        [float(d.get("runtime_speed_efficiency_pct", 0.0) or 0.0) for d in debug_samples]
    )
    avg_controller_effective_rate_hz = safe_mean(
        [float(d.get("controller_effective_rate_hz", 0.0) or 0.0) for d in debug_samples]
    )
    avg_controller_stride = safe_mean(
        [float(d.get("controller_update_stride", 1.0) or 1.0) for d in debug_samples]
    )
    avg_controller_last_dt_s = safe_mean(
        [float(d.get("controller_last_dt_s", 0.0) or 0.0) for d in debug_samples]
    )

    horizon_active_vals = []
    for d in debug_samples:
        try:
            horizon_active_vals.append(float(d.get("mpc_horizon_active", 0.0) or 0.0))
        except (TypeError, ValueError):
            continue
    avg_mpc_horizon_active = safe_mean(horizon_active_vals)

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
            "corr_horizon_rate_vs_controller_advance_ms": float(safe_corr(x_vals, y_vals)),
            "avg_sim_seconds_per_wall_second": float(safe_mean(sim_vals)),
            "avg_runtime_speed_efficiency_pct": float(safe_mean(eff_vals)),
            "best_sim_seconds_per_wall_second": float(best.get("avg_sim_seconds_per_wall_second", 0.0) or 0.0),
            "best_controller_rate_hz": float(best.get("controller_rate_hz", 0.0) or 0.0),
            "best_mpc_horizon": int(best.get("mpc_horizon", 0) or 0),
        }

    return {
        "global_corr_horizon_rate_vs_controller_advance_ms": float(safe_corr(global_x, global_y)),
        "global_avg_sim_seconds_per_wall_second": float(
            safe_mean([float(r.get("avg_sim_seconds_per_wall_second", 0.0) or 0.0) for r in results])
        ),
        "global_avg_runtime_speed_efficiency_pct": float(
            safe_mean([float(r.get("avg_runtime_speed_efficiency_pct", 0.0) or 0.0) for r in results])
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
    ensure_dirs()
    args = parse_args()

    xml_candidates = discover_xmls(ASSETS_DIR)
    if not xml_candidates:
        raise RuntimeError("No XML files discovered under data/assets.")

    xml_rel = str(args.xml or xml_candidates[0]).strip()
    if xml_rel not in xml_candidates:
        raise ValueError(f"Unknown XML '{xml_rel}'.")

    controller_rates_hz = parse_csv_floats(str(args.controller_rates_hz))
    mpc_horizons = parse_csv_ints(str(args.mpc_horizons))
    scales = parse_csv_floats(str(args.scales))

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
    wait_for_runtime(state, timeout_s=12.0)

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

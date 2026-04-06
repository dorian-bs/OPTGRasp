"""Profile true maximal time scale and optimal batch size across controller configs.

Role in runtime architecture:
    Two-phase profiling tool:
    - Phase 1: Sweeps optimization speed scale for PID (multiple sampling rates)
      and MPC (multiple rate/horizon combos) to find where sim/wall saturates
      (CPU-bound plateau) — the true maximal time scale.
    - Phase 2: Sweeps (pop_size × workers) combos at the saturation scale to
      find the batch size that maximises individuals/wall-second throughput.
Key collaborators:
    - `run.architecture.profile_unified` (shared helpers)
    - `robot_grasp.optimization.headless_runner.run_headless_optimization_batch`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Phase 1 resets the runtime between each (controller_config, scale) pair.
    - Phase 2 lets run_headless_optimization_batch manage its own thread lifecycle.
    - Keep all measurements headless-no-render for isolation.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path

# ── Ensure project root is importable ──────────────────────────────────────
_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPT_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))

# profile_unified is a sibling script, not a package — insert its directory.
sys.path.insert(0, str(_SCRIPT_DIR))

import profile_unified as unified

from robot_grasp.config.paths import PLOTS_DIR
from robot_grasp.optimization.headless_runner import (
    discover_optimizable_xmls,
    run_headless_optimization_batch,
)
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

# ── Output directory ───────────────────────────────────────────────────────
OUTPUT_DIR = PLOTS_DIR / "performance_profile"

# ── Saturation threshold ───────────────────────────────────────────────────
# A scale is saturated when sim/wall gain over the previous step is below this.
_SATURATION_GAIN_PCT_THRESHOLD = 4.0


# ═══════════════════════════════════════════════════════════════════════════
#  Shared helpers
# ═══════════════════════════════════════════════════════════════════════════

def _safe_mean(values: list[float]) -> float:
    return float(statistics.fmean(values)) if values else 0.0


def _parse_csv_floats(text: str) -> list[float]:
    out: list[float] = []
    for token in str(text or "").split(","):
        t = token.strip()
        if t:
            out.append(float(t))
    return out


def _parse_csv_ints(text: str) -> list[int]:
    out: list[int] = []
    for token in str(text or "").split(","):
        t = token.strip()
        if t:
            out.append(int(float(t)))
    return out


def _parse_mpc_combos(text: str) -> list[tuple[float, int]]:
    """Parse 'rate:horizon' comma-separated combo text."""
    combos: list[tuple[float, int]] = []
    for token in str(text or "").split(","):
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            parts = token.split(":")
            combos.append((float(parts[0].strip()), int(parts[1].strip())))
        else:
            combos.append((float(token), 12))
    return combos


# ═══════════════════════════════════════════════════════════════════════════
#  Phase 1: Timescale saturation sweep
# ═══════════════════════════════════════════════════════════════════════════

def _sample_one_scale(
    state: SharedState,
    scale: float,
    warmup_s: float,
    sample_s: float,
    poll_s: float = 0.05,
) -> dict:
    """Measure sim/wall and loop metrics at the current state config and given scale.

    headless_no_render is kept False so that the full _append_plot_and_debug
    telemetry path runs and populates debug_info["runtime_perf"].  When both
    headless_no_render=True and optimization_running=True, the loop uses the
    fast-path that skips debug_info publication entirely, leaving runtime_perf
    empty — matching the documented profile_unified compatibility constraint.
    """
    with state.lock:
        state.mode = "run"
        state.headless_no_render = False
        state.optimization_running = True
        state.optimization_speed_scale = float(scale)
        state.runtime_sample_drop_count = 0
        rq = getattr(state, "runtime_sample_queue", None)
        if rq is not None:
            rq.clear()

    unified._request_reset_and_wait(state)
    time.sleep(float(max(0.1, warmup_s)))

    perf_windows: list[dict] = []
    deadline = time.perf_counter() + float(max(0.25, sample_s))
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            rp = dict(dbg.get("runtime_perf", {}) or {})
            if rp:
                perf_windows.append(rp)
        time.sleep(poll_s)

    sim_per_wall_vals = [float(w.get("sim_seconds_per_wall_second", 0.0) or 0.0) for w in perf_windows]
    loop_hz_vals = [float(w.get("loop_rate_hz", 0.0) or 0.0) for w in perf_windows]
    compute_util_vals = [float(w.get("compute_utilization_pct", 0.0) or 0.0) for w in perf_windows]
    sleep_share_vals = [float(w.get("sleep_share_pct", 0.0) or 0.0) for w in perf_windows]

    ctrl_advance_ms: list[float] = []
    observe_ms: list[float] = []
    for w in perf_windows:
        sa = dict(w.get("stage_avg_ms", {}) or {})
        ctrl_advance_ms.append(float(sa.get("controller_advance", 0.0) or 0.0))
        observe_ms.append(float(sa.get("observe", 0.0) or 0.0))

    ctrl_share: list[float] = []
    for w in perf_windows:
        sp = dict(w.get("stage_share_pct", {}) or {})
        ctrl_share.append(float(sp.get("controller_advance", 0.0) or 0.0))

    return {
        "speed_scale": float(scale),
        "window_count": int(len(perf_windows)),
        "avg_sim_per_wall": float(_safe_mean(sim_per_wall_vals)),
        "avg_loop_hz": float(_safe_mean(loop_hz_vals)),
        "avg_compute_util_pct": float(_safe_mean(compute_util_vals)),
        "avg_sleep_share_pct": float(_safe_mean(sleep_share_vals)),
        "avg_controller_advance_ms": float(_safe_mean(ctrl_advance_ms)),
        "avg_observe_ms": float(_safe_mean(observe_ms)),
        "avg_controller_advance_share_pct": float(_safe_mean(ctrl_share)),
    }


def _find_saturation(results: list[dict]) -> dict:
    """Find the true saturation scale (where sim/wall stops growing meaningfully)."""
    sorted_r = sorted(results, key=lambda r: float(r.get("speed_scale", 0.0)))
    if not sorted_r:
        return {"saturation_scale": 1.0, "max_sim_per_wall": 0.0, "saturation_idx": 0}

    best_sim_per_wall = float(sorted_r[0].get("avg_sim_per_wall", 0.0))
    saturation_scale = float(sorted_r[0].get("speed_scale", 1.0))
    saturation_idx = 0

    for i in range(1, len(sorted_r)):
        curr = float(sorted_r[i].get("avg_sim_per_wall", 0.0))
        prev = best_sim_per_wall
        if prev <= 0.0:
            continue
        gain_pct = (curr - prev) / prev * 100.0
        if gain_pct < _SATURATION_GAIN_PCT_THRESHOLD:
            break
        best_sim_per_wall = curr
        saturation_scale = float(sorted_r[i].get("speed_scale", 1.0))
        saturation_idx = i

    return {
        "saturation_scale": saturation_scale,
        "max_sim_per_wall": best_sim_per_wall,
        "saturation_idx": saturation_idx,
    }


def run_phase1_sweep(
    xml_rel: str,
    *,
    pid_rates_hz: list[float],
    mpc_combos: list[tuple[float, int]],
    scales: list[float],
    fidelity_profile: str,
    warmup_s: float,
    sample_s: float,
) -> list[dict]:
    """Phase 1: Sweep all controller configs × scales on one shared PhysicsThread."""
    state = SharedState()
    with state.lock:
        state.xml_file = str(xml_rel)
        state.mode = "run"
        state.scenario_id = "manual_hold"
        state.target_force = 1.0
        state.position_target = 0.0
        state.lift_target = 0.0
        state.headless_no_render = False  # keep full telemetry path (runtime_perf)
        state.optimization_running = True
        state.optimization_speed_scale = 1.0
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(fidelity_profile or "faithful")
        )
        state.controller_type = "PID"
        state.controller_sampling_rate_hz = float(pid_rates_hz[0] if pid_rates_hz else 75.0)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(xml_rel)

    worker = PhysicsThread(state)
    worker.daemon = True
    worker.start()
    unified._wait_for_runtime(state)

    config_results: list[dict] = []

    try:
        # ── PID sweep ────────────────────────────────────────────────────
        for rate_hz in pid_rates_hz:
            rate_hz_f = float(
                max(
                    ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                    min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, rate_hz),
                )
            )
            label = f"PID_{int(rate_hz_f)}Hz"
            print(f"  [phase1] {label} | {len(scales)} scales")

            with state.lock:
                state.controller_type = "PID"
                state.controller_sampling_rate_hz = rate_hz_f
                state.pid_controller_sampling_rate_hz = rate_hz_f

            scale_rows: list[dict] = []
            for scale in scales:
                row = _sample_one_scale(state, float(scale), warmup_s, sample_s)
                row["label"] = label
                row["controller_type"] = "PID"
                row["controller_rate_hz"] = rate_hz_f
                row["mpc_horizon"] = 0
                scale_rows.append(row)
                print(
                    f"    scale={scale:.0f}x  sim/wall={row['avg_sim_per_wall']:.2f}"
                    f"  loop={row['avg_loop_hz']:.0f}Hz"
                    f"  ctrl={row['avg_controller_advance_ms']:.3f}ms"
                )

            sat = _find_saturation(scale_rows)
            config_results.append({
                "label": label,
                "controller_type": "PID",
                "controller_rate_hz": rate_hz_f,
                "mpc_horizon": 0,
                "saturation_scale": float(sat["saturation_scale"]),
                "max_sim_per_wall": float(sat["max_sim_per_wall"]),
                "scale_rows": scale_rows,
            })
            print(
                f"  [phase1] {label} → saturation at {sat['saturation_scale']:.0f}x "
                f"({sat['max_sim_per_wall']:.2f} sim/wall)"
            )

        # ── MPC sweep ────────────────────────────────────────────────────
        for rate_hz, horizon in mpc_combos:
            rate_hz_f = float(
                max(
                    ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                    min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, rate_hz),
                )
            )
            horizon_i = int(
                max(
                    ui_defaults.MPC_HORIZON_MIN,
                    min(ui_defaults.MPC_HORIZON_MAX, horizon),
                )
            )
            label = f"MPC_{int(rate_hz_f)}Hz_H{horizon_i}"
            print(f"  [phase1] {label} | {len(scales)} scales")

            with state.lock:
                state.controller_type = "MPC"
                state.controller_sampling_rate_hz = rate_hz_f
                state.mpc_controller_sampling_rate_hz = rate_hz_f
                state.mpc_horizon = horizon_i

            scale_rows2: list[dict] = []
            for scale in scales:
                row = _sample_one_scale(state, float(scale), warmup_s, sample_s)
                row["label"] = label
                row["controller_type"] = "MPC"
                row["controller_rate_hz"] = rate_hz_f
                row["mpc_horizon"] = horizon_i
                scale_rows2.append(row)
                print(
                    f"    scale={scale:.0f}x  sim/wall={row['avg_sim_per_wall']:.2f}"
                    f"  loop={row['avg_loop_hz']:.0f}Hz"
                    f"  ctrl={row['avg_controller_advance_ms']:.3f}ms"
                )

            sat2 = _find_saturation(scale_rows2)
            config_results.append({
                "label": label,
                "controller_type": "MPC",
                "controller_rate_hz": rate_hz_f,
                "mpc_horizon": horizon_i,
                "saturation_scale": float(sat2["saturation_scale"]),
                "max_sim_per_wall": float(sat2["max_sim_per_wall"]),
                "scale_rows": scale_rows2,
            })
            print(
                f"  [phase1] {label} → saturation at {sat2['saturation_scale']:.0f}x "
                f"({sat2['max_sim_per_wall']:.2f} sim/wall)"
            )

    finally:
        with state.lock:
            state.mode = "quit"
        worker.join(timeout=8.0)

    return config_results


# ═══════════════════════════════════════════════════════════════════════════
#  Phase 2: Batch size sweep
# ═══════════════════════════════════════════════════════════════════════════

def _valid_worker_counts(pop_size: int, max_workers: int) -> list[int]:
    """Return all divisors of pop_size that are ≤ max_workers, in ascending order."""
    cpu_count = int(max(1, os.cpu_count() or 1))
    cap = int(min(max_workers, cpu_count, pop_size))
    return sorted({w for w in range(1, cap + 1) if pop_size % w == 0})


def _run_batch_case(
    xml_rel: str,
    pop_size: int,
    workers: int,
    speed_scale: float,
    fidelity_profile: str,
    controller_type: str,
    controller_rate_hz: float,
    mpc_horizon: int,
    generations: int,
) -> dict:
    """Run one headless optimization batch and return throughput metrics."""
    config = dict(ui_defaults.optimization_preferences_defaults())
    config.update(
        {
            "optimization_pop_size": int(pop_size),
            "optimization_parallel_workers": int(workers),
            "optimization_generations": int(generations),
            "optimization_runtime_speed_scale": float(speed_scale),
            "optimization_fidelity_profile": str(
                ui_defaults.canonical_optimization_fidelity_profile(fidelity_profile or "faithful")
            ),
            "optimization_sensor_families_text": "ideal",
            "optimization_scenarios_text": "manual_hold",
            "optimization_controller_types_text": str(controller_type).upper(),
            "optimization_sensor_model_strict_mode": False,
            "optimization_coevolve_material": False,
            "optimization_coevolve_controller": False,
        }
    )
    if str(controller_type).upper() == "MPC":
        config["mpc_horizon"] = int(mpc_horizon)
        config["controller_sampling_rate_hz"] = float(controller_rate_hz)
        config["mpc_controller_sampling_rate_hz"] = float(controller_rate_hz)
    else:
        config["controller_sampling_rate_hz"] = float(controller_rate_hz)
        config["pid_controller_sampling_rate_hz"] = float(controller_rate_hz)

    wall_start = time.perf_counter()
    rows = run_headless_optimization_batch(config, [xml_rel], result_prefix="batch_profile")
    wall_elapsed = float(max(1e-9, time.perf_counter() - wall_start))

    total_individuals = int(pop_size) * int(generations)
    individuals_per_wall_s = float(total_individuals) / wall_elapsed

    runtime_metrics: dict = {}
    if rows:
        from robot_grasp.config.paths import CONTROLLER_CONFIG_DIR
        row = dict(rows[0])
        result_file = str(row.get("result_file", "") or "")
        if result_file:
            try:
                rpath = CONTROLLER_CONFIG_DIR / "optimization_results" / result_file
                payload = json.loads(rpath.read_text(encoding="utf-8"))
                runtime_metrics = dict(payload.get("runtime_metrics", {}) or {})
            except Exception:
                pass

    return {
        "pop_size": int(pop_size),
        "workers": int(workers),
        "generations": int(generations),
        "wall_s": round(wall_elapsed, 3),
        "total_individuals": int(total_individuals),
        "individuals_per_wall_s": round(individuals_per_wall_s, 3),
        "controller_type": str(controller_type).upper(),
        "controller_rate_hz": float(controller_rate_hz),
        "mpc_horizon": int(mpc_horizon),
        "speed_scale": float(speed_scale),
        "candidate_eval_wall_s_mean": float(
            runtime_metrics.get("candidate_eval_wall_s_mean", 0.0) or 0.0
        ),
        "worker_error_count": int(runtime_metrics.get("worker_error_count", 0) or 0),
    }


def run_phase2_sweep(
    xml_rel: str,
    *,
    pop_sizes: list[int],
    max_workers: int,
    saturation_scale: float,
    fidelity_profile: str,
    controller_type: str,
    controller_rate_hz: float,
    mpc_horizon: int,
    generations: int,
    repeats: int,
) -> list[dict]:
    """Phase 2: Sweep pop_size × workers to find optimal batch size."""
    controller_label = (
        f"{controller_type.upper()}_{int(controller_rate_hz)}Hz_H{mpc_horizon}"
        if controller_type.upper() == "MPC"
        else f"PID_{int(controller_rate_hz)}Hz"
    )
    print(
        f"  [phase2] {controller_label} | scale={saturation_scale:.0f}x | "
        f"pop_sizes={pop_sizes} | max_workers={max_workers}"
    )

    batch_rows: list[dict] = []
    for pop_size in pop_sizes:
        for w_count in _valid_worker_counts(pop_size, max_workers):
            for rep in range(1, repeats + 1):
                print(
                    f"    pop={pop_size} workers={w_count} rep={rep} ...",
                    end="", flush=True,
                )
                row = _run_batch_case(
                    xml_rel,
                    pop_size=pop_size,
                    workers=w_count,
                    speed_scale=saturation_scale,
                    fidelity_profile=fidelity_profile,
                    controller_type=controller_type,
                    controller_rate_hz=controller_rate_hz,
                    mpc_horizon=mpc_horizon,
                    generations=generations,
                )
                row["repeat"] = int(rep)
                batch_rows.append(row)
                print(
                    f"  wall={row['wall_s']:.2f}s"
                    f"  ind/s={row['individuals_per_wall_s']:.2f}"
                    f"  errors={row['worker_error_count']}"
                )

    return batch_rows


def _summarise_phase2(batch_rows: list[dict]) -> list[dict]:
    """Aggregate repeats and rank by individuals_per_wall_s descending."""
    from collections import defaultdict

    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in batch_rows:
        key = (int(row["pop_size"]), int(row["workers"]), str(row["controller_type"]))
        grouped[key].append(row)

    summaries: list[dict] = []
    for (pop_size, workers, ctrl_type), rows in grouped.items():
        ind_s_vals = [float(r["individuals_per_wall_s"]) for r in rows]
        wall_vals = [float(r["wall_s"]) for r in rows]
        summaries.append(
            {
                "pop_size": int(pop_size),
                "workers": int(workers),
                "controller_type": str(ctrl_type),
                "individuals_per_wall_s_mean": round(_safe_mean(ind_s_vals), 3),
                "individuals_per_wall_s_max": round(max(ind_s_vals), 3),
                "wall_s_mean": round(_safe_mean(wall_vals), 3),
                "repeats": int(len(rows)),
                "error_count_total": int(sum(int(r["worker_error_count"]) for r in rows)),
            }
        )

    summaries.sort(key=lambda s: s["individuals_per_wall_s_mean"], reverse=True)
    return summaries


# ═══════════════════════════════════════════════════════════════════════════
#  CLI
# ═══════════════════════════════════════════════════════════════════════════

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Find the true maximal optimization time scale and optimal batch size.\n"
            "Phase 1 sweeps speed scales for PID and MPC configs to find sim/wall saturation.\n"
            "Phase 2 sweeps pop_size × workers to maximize individuals/wall-second."
        )
    )
    parser.add_argument(
        "--xml",
        type=str,
        default="",
        help="XML path relative to data/assets. Defaults to first discoverable XML.",
    )
    # ── Phase 1 args ──────────────────────────────────────────────────────
    parser.add_argument(
        "--scales",
        type=str,
        default="1,2,4,6,8,10,12,15,20,25,30,40",
        help="Comma-separated speed scales to sweep.",
    )
    parser.add_argument(
        "--pid-rates-hz",
        type=str,
        default="25,50,75,100,120",
        help="Comma-separated PID controller sampling rates (Hz).",
    )
    parser.add_argument(
        "--mpc-combos",
        type=str,
        default="25:6,50:12,75:24",
        help="Comma-separated 'rate_hz:horizon' MPC combos.",
    )
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default=str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")),
    )
    parser.add_argument("--warmup-s", type=float, default=0.8)
    parser.add_argument("--sample-s", type=float, default=1.5)
    # ── Phase 2 args ──────────────────────────────────────────────────────
    parser.add_argument(
        "--batch-pop-sizes",
        type=str,
        default="4,8,16,32",
        help="Comma-separated population sizes for batch sweep.",
    )
    parser.add_argument(
        "--batch-max-workers",
        type=int,
        default=8,
        help="Maximum parallel workers for batch sweep.",
    )
    parser.add_argument(
        "--batch-controller-type",
        type=str,
        default="PID",
        help="Controller type for batch sweep (PID or MPC).",
    )
    parser.add_argument(
        "--batch-controller-rate-hz",
        type=float,
        default=75.0,
        help="Controller sampling rate (Hz) for batch sweep.",
    )
    parser.add_argument(
        "--batch-mpc-horizon",
        type=int,
        default=12,
        help="MPC horizon for batch sweep (ignored for PID).",
    )
    parser.add_argument(
        "--batch-generations",
        type=int,
        default=1,
        help="Generations per batch run (keep at 1 for timing isolation).",
    )
    parser.add_argument(
        "--batch-repeats",
        type=int,
        default=1,
        help="Repeats per (pop_size, workers) combo.",
    )
    parser.add_argument(
        "--batch-scale-override",
        type=float,
        default=0.0,
        help="Override batch phase speed scale (0 = use saturation scale from Phase 1).",
    )
    # ── Skip flags ────────────────────────────────────────────────────────
    parser.add_argument(
        "--skip-phase1",
        action="store_true",
        help="Skip Phase 1 (timescale saturation sweep).",
    )
    parser.add_argument(
        "--skip-phase2",
        action="store_true",
        help="Skip Phase 2 (batch size sweep).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="",
        help="Output JSON path. Defaults to timestamped file under data/plots/performance_profile/.",
    )
    return parser.parse_args()


def _print_phase1_summary(phase1_configs: list[dict]) -> None:
    print("\n" + "=" * 72)
    print("PHASE 1 SUMMARY — True maximal scale by controller config")
    print("=" * 72)
    print(f"{'Config':<28} {'Sat. scale':>10}  {'Max sim/wall':>13}")
    print("-" * 58)
    for cfg in sorted(phase1_configs, key=lambda c: -c["max_sim_per_wall"]):
        print(
            f"{cfg['label']:<28}"
            f" {cfg['saturation_scale']:>10.0f}x"
            f"  {cfg['max_sim_per_wall']:>12.2f}"
        )
    print("=" * 72)


def _print_phase2_summary(summaries: list[dict]) -> None:
    print("\n" + "=" * 72)
    print("PHASE 2 SUMMARY — Optimal batch size (ranked by individuals/wall-s)")
    print("=" * 72)
    print(
        f"{'pop_size':>9} {'workers':>8} {'ctrl':>6}"
        f" {'ind/s (mean)':>13} {'wall_s':>8} {'errors':>7}"
    )
    print("-" * 58)
    for s in summaries[:20]:
        print(
            f"{s['pop_size']:>9}"
            f" {s['workers']:>8}"
            f" {s['controller_type']:>6}"
            f" {s['individuals_per_wall_s_mean']:>13.2f}"
            f" {s['wall_s_mean']:>8.2f}"
            f" {s['error_count_total']:>7}"
        )
    print("=" * 72)
    if summaries:
        best = summaries[0]
        print(
            f"\nOptimal batch: pop_size={best['pop_size']}"
            f"  workers={best['workers']}"
            f"  → {best['individuals_per_wall_s_mean']:.2f} individuals/wall-s"
        )


def main() -> int:
    args = parse_args()

    xmls = unified.discover_xmls()
    if not xmls:
        raise RuntimeError("No XML files discovered under data/assets.")
    xml_rel = str(args.xml or xmls[0]).strip()
    if xml_rel not in xmls:
        raise ValueError(f"Unknown XML '{xml_rel}'. Available: {xmls[:5]}")

    scales = sorted(set(_parse_csv_floats(str(args.scales))))
    pid_rates = sorted(set(_parse_csv_floats(str(args.pid_rates_hz))))
    mpc_combos = _parse_mpc_combos(str(args.mpc_combos))
    pop_sizes = sorted(set(_parse_csv_ints(str(args.batch_pop_sizes))))
    fidelity = str(
        ui_defaults.canonical_optimization_fidelity_profile(str(args.fidelity_profile or "faithful"))
    )

    if not scales:
        raise ValueError("No speed scales provided.")
    if not pid_rates and not mpc_combos:
        raise ValueError("No PID rates or MPC combos provided for Phase 1.")

    run_ts = time.strftime("%Y%m%d_%H%M%S")
    label = f"run_{run_ts}_max_timescale"
    output_path = (
        Path(str(args.output)).resolve()
        if str(args.output).strip()
        else (OUTPUT_DIR / label / "max_timescale_results.json")
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n[profile_max_timescale] XML: {xml_rel}")
    print(f"[profile_max_timescale] Fidelity: {fidelity}")
    print(f"[profile_max_timescale] Scales: {scales}")
    print(f"[profile_max_timescale] Output: {output_path}\n")

    phase1_configs: list[dict] = []
    phase2_summaries: list[dict] = []
    phase2_raw_rows: list[dict] = []

    # ── Phase 1 ───────────────────────────────────────────────────────────
    if not args.skip_phase1:
        print("=" * 72)
        print("PHASE 1: Timescale saturation sweep")
        print("=" * 72)
        t0 = time.perf_counter()
        phase1_configs = run_phase1_sweep(
            xml_rel,
            pid_rates_hz=pid_rates,
            mpc_combos=mpc_combos,
            scales=scales,
            fidelity_profile=fidelity,
            warmup_s=float(args.warmup_s),
            sample_s=float(args.sample_s),
        )
        phase1_wall_s = time.perf_counter() - t0
        print(f"\n[phase1] completed in {phase1_wall_s:.1f}s")
        _print_phase1_summary(phase1_configs)
    else:
        print("[profile_max_timescale] Phase 1 skipped.")

    # ── Derive batch scale ────────────────────────────────────────────────
    if float(args.batch_scale_override) > 0.0:
        batch_scale = float(args.batch_scale_override)
    elif phase1_configs:
        # Use the PID saturation scale (PID is the fast loop baseline).
        pid_configs = [c for c in phase1_configs if c["controller_type"] == "PID"]
        if pid_configs:
            batch_scale = float(max(c["saturation_scale"] for c in pid_configs))
        else:
            batch_scale = float(max(c["saturation_scale"] for c in phase1_configs))
    else:
        batch_scale = 20.0  # Reasonable default if Phase 1 was skipped

    print(f"\n[profile_max_timescale] Batch phase speed scale: {batch_scale:.0f}x")

    # ── Phase 2 ───────────────────────────────────────────────────────────
    if not args.skip_phase2:
        print("\n" + "=" * 72)
        print("PHASE 2: Batch size sweep")
        print("=" * 72)
        t0 = time.perf_counter()
        phase2_raw_rows = run_phase2_sweep(
            xml_rel,
            pop_sizes=pop_sizes,
            max_workers=int(args.batch_max_workers),
            saturation_scale=batch_scale,
            fidelity_profile=fidelity,
            controller_type=str(args.batch_controller_type).upper(),
            controller_rate_hz=float(args.batch_controller_rate_hz),
            mpc_horizon=int(args.batch_mpc_horizon),
            generations=int(args.batch_generations),
            repeats=int(args.batch_repeats),
        )
        phase2_summaries = _summarise_phase2(phase2_raw_rows)
        phase2_wall_s = time.perf_counter() - t0
        print(f"\n[phase2] completed in {phase2_wall_s:.1f}s")
        _print_phase2_summary(phase2_summaries)
    else:
        print("[profile_max_timescale] Phase 2 skipped.")

    # ── Write output ──────────────────────────────────────────────────────
    payload = {
        "created_at_epoch_s": float(time.time()),
        "xml": str(xml_rel),
        "fidelity_profile": str(fidelity),
        "scales": [float(s) for s in scales],
        "pid_rates_hz": [float(r) for r in pid_rates],
        "mpc_combos": [{"rate_hz": float(r), "horizon": int(h)} for r, h in mpc_combos],
        "saturation_threshold_pct": float(_SATURATION_GAIN_PCT_THRESHOLD),
        "batch_scale_used": float(batch_scale),
        "phase1": {
            "configs": [
                {
                    "label": str(c["label"]),
                    "controller_type": str(c["controller_type"]),
                    "controller_rate_hz": float(c["controller_rate_hz"]),
                    "mpc_horizon": int(c["mpc_horizon"]),
                    "saturation_scale": float(c["saturation_scale"]),
                    "max_sim_per_wall": float(c["max_sim_per_wall"]),
                    "scale_rows": [dict(r) for r in c["scale_rows"]],
                }
                for c in phase1_configs
            ]
        },
        "phase2": {
            "batch_controller_type": str(args.batch_controller_type).upper(),
            "batch_controller_rate_hz": float(args.batch_controller_rate_hz),
            "batch_mpc_horizon": int(args.batch_mpc_horizon),
            "generations": int(args.batch_generations),
            "raw_rows": [dict(r) for r in phase2_raw_rows],
            "summaries": [dict(s) for s in phase2_summaries],
        },
    }

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"\n[profile_max_timescale] wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

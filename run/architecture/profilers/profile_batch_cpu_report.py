"""Batch CPU performance profiler for PID/MPC x batch-size x control-rate.

Role in runtime architecture:
    Collects CPU frequency, utilisation, per-stage timings and controller
    overhead for a matrix of (controller, rate, batch_size) configurations.
Key collaborators:
    - _measure_stages.collect_stage_timings, aggregate_stage_timings
    - _profiler_utils.build_shared_state, wait_for_runtime
Invariants and safety constraints:
    - Read-only measurement; does not alter runtime behaviour.
    - Each configuration gets a fresh SharedState + PhysicsThread.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import psutil

_SCRIPT_DIR = Path(__file__).resolve().parent
_ARCH_DIR = _SCRIPT_DIR.parent
_ROOT_DIR = _ARCH_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))
sys.path.insert(0, str(_ARCH_DIR / "_internal"))

from _measure_stages import aggregate_stage_timings
from _profiler_utils import build_shared_state, safe_mean, safe_stdev, wait_for_runtime
from robot_grasp.ui.runtime.physics import PhysicsThread

# ── Configuration matrix ────────────────────────────────────────────────
CONFIGS = [
    {"controller": "PID", "rate_hz": 50.0, "horizon": 10},
    {"controller": "PID", "rate_hz": 75.0, "horizon": 10},
    {"controller": "MPC", "rate_hz": 50.0, "horizon": 10},
    {"controller": "MPC", "rate_hz": 75.0, "horizon": 10},
]
BATCH_SIZES = [8, 32]
SPEED_SCALE = 22.0  # max speed scale
SCENARIO = "interaction_stress_long"
WARMUP_S = 4.0
SAMPLE_S = 8.0
POLL_S = 0.06


def _collect_hw_snapshot() -> dict:
    """Snapshot CPU frequency, utilisation and memory."""
    freq = psutil.cpu_freq()
    mem = psutil.virtual_memory()
    per_cpu = psutil.cpu_percent(interval=0.5, percpu=True)
    return {
        "cpu_freq_mhz_current": freq.current if freq else 0.0,
        "cpu_freq_mhz_min": freq.min if freq else 0.0,
        "cpu_freq_mhz_max": freq.max if freq else 0.0,
        "cpu_percent_overall": psutil.cpu_percent(interval=0.0),
        "cpu_percent_per_core": per_cpu,
        "cpu_percent_mean": safe_mean(per_cpu),
        "cpu_percent_max_core": max(per_cpu) if per_cpu else 0.0,
        "cpu_cores_above_50pct": sum(1 for c in per_cpu if c > 50.0),
        "ram_used_gb": round(mem.used / (1024 ** 3), 2),
        "ram_total_gb": round(mem.total / (1024 ** 3), 2),
        "ram_percent": mem.percent,
    }


def _run_single_worker(xml_rel: str, cfg: dict) -> dict:
    """Run a single PhysicsThread and collect stage timings + CPU snapshot."""
    hw_before = _collect_hw_snapshot()
    proc_before = time.process_time()
    wall_before = time.perf_counter()

    state = build_shared_state(
        xml_rel,
        controller_type=cfg["controller"],
        headless=True,
        speed_scale=SPEED_SCALE,
        controller_rate_hz=cfg["rate_hz"],
    )
    with state.lock:
        state.scenario_id = SCENARIO

    thread = PhysicsThread(state)
    thread.daemon = True
    thread.start()

    try:
        wait_for_runtime(state, timeout_s=30.0)
        time.sleep(WARMUP_S)

        snapshots: list[dict] = []
        effective_sim_rates: list[float] = []
        speed_efficiencies: list[float] = []
        controller_eff_rates: list[float] = []
        deadline = time.perf_counter() + SAMPLE_S
        while time.perf_counter() < deadline:
            with state.lock:
                dbg = dict(getattr(state, "debug_info", {}) or {})
                perf = dict(dbg.get("runtime_perf", {}) or {})
            if perf and perf.get("window_loops", 0) > 0:
                snapshots.append(dict(perf))
            try:
                effective_sim_rates.append(
                    float(dbg.get("optimization_effective_sim_rate", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                speed_efficiencies.append(
                    float(dbg.get("optimization_speed_efficiency", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            try:
                controller_eff_rates.append(
                    float(dbg.get("controller_effective_rate_hz", 0.0) or 0.0)
                )
            except (TypeError, ValueError):
                pass
            time.sleep(POLL_S)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)

    agg = aggregate_stage_timings(snapshots)

    # Effective speed scale = sim_seconds_per_wall_second (what the CPU actually achieved)
    sim_per_wall_values = [
        float(s.get("sim_seconds_per_wall_second", 0.0) or 0.0) for s in snapshots
    ]

    wall_after = time.perf_counter()
    proc_after = time.process_time()
    hw_after = _collect_hw_snapshot()

    wall_s = wall_after - wall_before
    cpu_s = proc_after - proc_before

    return {
        "aggregate": agg,
        "wall_s": round(wall_s, 3),
        "cpu_s": round(cpu_s, 3),
        "cpu_util_pct": round(100.0 * cpu_s / max(1e-9, wall_s), 2),
        "hw_before": hw_before,
        "hw_after": hw_after,
        "snapshot_count": len(snapshots),
        "effective_sim_rate_mean": round(safe_mean(sim_per_wall_values), 3),
        "effective_speed_scale": round(safe_mean(sim_per_wall_values), 3),
        "requested_speed_scale": SPEED_SCALE,
        "speed_efficiency_pct": round(
            100.0 * safe_mean(sim_per_wall_values) / max(1e-9, SPEED_SCALE), 1
        ),
        "effective_sim_rate_from_dbg": round(safe_mean(effective_sim_rates), 3),
        "speed_efficiency_from_dbg": round(safe_mean(speed_efficiencies), 3),
        "controller_effective_rate_hz": round(safe_mean(controller_eff_rates), 2),
    }


def _run_batch_sequential(xml_rel: str, cfg: dict, batch_size: int) -> list[dict]:
    """Run batch_size sequential workers (simulating sequential batch eval)."""
    return [_run_single_worker(xml_rel, cfg) for _ in range(batch_size)]


def _run_batch_parallel(xml_rel: str, cfg: dict, batch_size: int) -> list[dict]:
    """Run batch_size parallel workers via ProcessPoolExecutor."""
    with ProcessPoolExecutor(max_workers=batch_size) as pool:
        futures = [pool.submit(_run_single_worker, xml_rel, cfg) for _ in range(batch_size)]
        return [f.result() for f in as_completed(futures)]


def _hw_samples_during(xml_rel: str, cfg: dict, batch_size: int, parallel: bool) -> tuple[list[dict], list[dict]]:
    """Run batch and collect HW samples in background."""
    import threading

    hw_samples: list[dict] = []
    stop_event = threading.Event()

    def _sampler():
        while not stop_event.is_set():
            hw_samples.append(_collect_hw_snapshot())
            time.sleep(1.0)

    t = threading.Thread(target=_sampler, daemon=True)
    t.start()

    if parallel:
        results = _run_batch_parallel(xml_rel, cfg, batch_size)
    else:
        results = _run_batch_sequential(xml_rel, cfg, batch_size)

    stop_event.set()
    t.join(timeout=2.0)
    return results, hw_samples


def _aggregate_batch(results: list[dict], hw_samples: list[dict]) -> dict:
    """Aggregate a batch of worker results + HW samples."""
    loop_rates = [r["aggregate"].get("loop_rate_hz", 0.0) for r in results]
    compute_utils = [r["aggregate"].get("compute_utilization_pct", 0.0) for r in results]
    wall_times = [r["wall_s"] for r in results]
    cpu_times = [r["cpu_s"] for r in results]
    sleep_shares = [r["aggregate"].get("sleep_share_pct", 0.0) for r in results]
    eff_speed_scales = [r.get("effective_speed_scale", 0.0) for r in results]
    speed_efficiencies = [r.get("speed_efficiency_pct", 0.0) for r in results]
    ctrl_eff_rates = [r.get("controller_effective_rate_hz", 0.0) for r in results]

    stage_means_all: dict[str, list[float]] = {}
    stage_shares_all: dict[str, list[float]] = {}
    for r in results:
        for k, v in r["aggregate"].get("stage_means_ms", {}).items():
            stage_means_all.setdefault(k, []).append(v)
        for k, v in r["aggregate"].get("stage_share_pct", {}).items():
            stage_shares_all.setdefault(k, []).append(v)

    freq_samples = [s["cpu_freq_mhz_current"] for s in hw_samples if s["cpu_freq_mhz_current"] > 0]
    cpu_pct_samples = [s["cpu_percent_mean"] for s in hw_samples]
    ram_pct_samples = [s["ram_percent"] for s in hw_samples]
    cores_busy_samples = [s["cpu_cores_above_50pct"] for s in hw_samples]

    return {
        "workers": len(results),
        "requested_speed_scale": SPEED_SCALE,
        "effective_speed_scale_mean": round(safe_mean(eff_speed_scales), 2),
        "effective_speed_scale_min": round(min(eff_speed_scales) if eff_speed_scales else 0, 2),
        "effective_speed_scale_max": round(max(eff_speed_scales) if eff_speed_scales else 0, 2),
        "speed_efficiency_pct_mean": round(safe_mean(speed_efficiencies), 1),
        "controller_effective_rate_hz_mean": round(safe_mean(ctrl_eff_rates), 2),
        "loop_rate_hz_mean": round(safe_mean(loop_rates), 1),
        "loop_rate_hz_std": round(safe_stdev(loop_rates), 1),
        "compute_util_pct_mean": round(safe_mean(compute_utils), 1),
        "wall_s_mean": round(safe_mean(wall_times), 3),
        "wall_s_total": round(sum(wall_times), 3),
        "cpu_s_mean": round(safe_mean(cpu_times), 3),
        "cpu_s_total": round(sum(cpu_times), 3),
        "sleep_share_pct_mean": round(safe_mean(sleep_shares), 1),
        "stage_means_ms": {k: round(safe_mean(v), 3) for k, v in sorted(stage_means_all.items())},
        "stage_share_pct": {k: round(safe_mean(v), 1) for k, v in sorted(stage_shares_all.items())},
        "hw_cpu_freq_mhz_mean": round(safe_mean(freq_samples), 0),
        "hw_cpu_freq_mhz_min": round(min(freq_samples) if freq_samples else 0, 0),
        "hw_cpu_freq_mhz_max": round(max(freq_samples) if freq_samples else 0, 0),
        "hw_cpu_pct_mean": round(safe_mean(cpu_pct_samples), 1),
        "hw_cpu_pct_max": round(max(cpu_pct_samples) if cpu_pct_samples else 0, 1),
        "hw_cores_busy_mean": round(safe_mean(cores_busy_samples), 1),
        "hw_cores_busy_max": max(cores_busy_samples) if cores_busy_samples else 0,
        "hw_ram_pct_mean": round(safe_mean(ram_pct_samples), 1),
        "hw_ram_pct_max": round(max(ram_pct_samples) if ram_pct_samples else 0, 1),
        "hw_sample_count": len(hw_samples),
    }


def _system_info() -> dict:
    """Collect static system information."""
    freq = psutil.cpu_freq()
    return {
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_physical_cores": psutil.cpu_count(logical=False),
        "cpu_logical_cores": psutil.cpu_count(logical=True),
        "cpu_freq_mhz_base": freq.max if freq else 0.0,
        "ram_total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
        "python_version": sys.version.split()[0],
        "pid": os.getpid(),
    }


def main() -> int:
    from robot_grasp.config.paths import ASSETS_DIR, PLOTS_DIR, ensure_dirs

    ensure_dirs()

    xmls_dir = ASSETS_DIR
    xml_candidates = sorted(xmls_dir.glob("pincer/two_finger/*.xml"))
    if not xml_candidates:
        print("ERROR: No XML found", file=sys.stderr)
        return 1
    xml_rel = xml_candidates[0].relative_to(xmls_dir).as_posix()

    out_dir = PLOTS_DIR / "batch_cpu_report"
    out_dir.mkdir(parents=True, exist_ok=True)

    sys_info = _system_info()
    print(f"System: {sys_info['processor']} | {sys_info['cpu_physical_cores']}C/{sys_info['cpu_logical_cores']}T | {sys_info['ram_total_gb']}GB RAM")
    print(f"XML: {xml_rel}")
    print()

    all_results = {}

    for cfg in CONFIGS:
        for batch_size in BATCH_SIZES:
            label = f"{cfg['controller']}@{int(cfg['rate_hz'])}Hz_batch{batch_size}"
            print(f"{'-' * 50}")
            print(f"  Running: {label} (horizon={cfg['horizon']})")
            print(f"{'-' * 50}")

            t0 = time.perf_counter()
            results, hw_samples = _hw_samples_during(xml_rel, cfg, batch_size, parallel=True)
            elapsed = time.perf_counter() - t0

            agg = _aggregate_batch(results, hw_samples)
            agg["config"] = dict(cfg)
            agg["batch_size"] = batch_size
            agg["total_elapsed_s"] = round(elapsed, 2)
            all_results[label] = agg

            print(f"  Done in {elapsed:.1f}s | eff.scale={agg['effective_speed_scale_mean']:.1f}x "
                  f"(eff.={agg['speed_efficiency_pct_mean']:.0f}%) "
                  f"| ctrl={agg['controller_effective_rate_hz_mean']:.0f}Hz "
                  f"| CPU freq={agg['hw_cpu_freq_mhz_mean']:.0f}MHz "
                  f"| CPU pct={agg['hw_cpu_pct_mean']:.0f}% "
                  f"| cores>50pct={agg['hw_cores_busy_mean']:.0f}")
            print()

    payload = {
        "timestamp": datetime.now().isoformat(),
        "system": sys_info,
        "xml": xml_rel,
        "warmup_s": WARMUP_S,
        "sample_s": SAMPLE_S,
        "configs": CONFIGS,
        "batch_sizes": BATCH_SIZES,
        "results": all_results,
    }

    out_file = out_dir / f"batch_cpu_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with out_file.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Report saved: {out_file}")

    # ── Print summary table ─────────────────────────────────────────
    print()
    print(f"{'=' * 90}")
    print(f"  SUMMARY TABLE")
    print(f"{'=' * 90}")
    header = f"{'Config':<28} {'Eff.Scale':>9} {'Eff.%':>6} {'CtrlHz':>7} {'LoopHz':>7} {'CPU%':>6} {'FreqMHz':>8} {'Cores>50':>9} {'RAM%':>6} {'Wall(s)':>8}"
    print(header)
    print("-" * 110)
    for label, agg in all_results.items():
        print(
            f"{label:<28} "
            f"{agg['effective_speed_scale_mean']:>9.2f} "
            f"{agg['speed_efficiency_pct_mean']:>5.1f} "
            f"{agg['controller_effective_rate_hz_mean']:>7.1f} "
            f"{agg['loop_rate_hz_mean']:>7.0f} "
            f"{agg['hw_cpu_pct_mean']:>6.1f} "
            f"{agg['hw_cpu_freq_mhz_mean']:>8.0f} "
            f"{agg['hw_cores_busy_mean']:>9.1f} "
            f"{agg['hw_ram_pct_mean']:>6.1f} "
            f"{agg['total_elapsed_s']:>8.1f}"
        )

    # ── Stage breakdown ─────────────────────────────────────────────
    print()
    print(f"{'=' * 90}")
    print(f"  STAGE BREAKDOWN (pct of loop)")
    print(f"{'=' * 90}")
    all_stage_keys: set[str] = set()
    for agg in all_results.values():
        all_stage_keys.update(agg.get("stage_share_pct", {}).keys())
    stage_keys = sorted(all_stage_keys)

    hdr = f"{'Config':<28}" + "".join(f" {k[:14]:>14}" for k in stage_keys)
    print(hdr)
    print("-" * 90)
    for label, agg in all_results.items():
        shares = agg.get("stage_share_pct", {})
        row = f"{label:<28}" + "".join(f" {shares.get(k, 0.0):>13.1f}%" for k in stage_keys)
        print(row)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

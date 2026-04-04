"""Entrypoint and automation workflow for run.architecture.profile_parallel_optimization.

Role in runtime architecture:
    Profiles optimization-worker scaling and orchestration overhead for
    process-parallel candidate evaluation.
Key collaborators:
    - `robot_grasp.optimization.headless_runner.discover_optimizable_xmls`
    - `robot_grasp.optimization.headless_runner.run_headless_optimization_batch`
    - `robot_grasp.config.paths.CONTROLLER_CONFIG_DIR`
    - `robot_grasp.ui.runtime.shared.defaults.optimization_preferences_defaults`
Invariants and safety constraints:
    - Keep worker-count sweeps deterministic for fixed XML/config inputs.
    - Preserve optimization realism settings while measuring orchestration cost.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from robot_grasp.config.paths import CONTROLLER_CONFIG_DIR
from robot_grasp.optimization.headless_runner import (
    discover_optimizable_xmls,
    run_headless_optimization_batch,
)
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def _safe_float(raw_value, fallback=0.0):
    try:
        return float(raw_value)
    except (TypeError, ValueError):
        return float(fallback)


def _safe_mean(values):
    if not values:
        return 0.0
    return float(statistics.fmean(values))


def _safe_p95(values):
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return float(ordered[0])
    idx = int(round(0.95 * float(len(ordered) - 1)))
    idx = max(0, min(len(ordered) - 1, idx))
    return float(ordered[idx])


def _build_config(args):
    config = dict(ui_defaults.optimization_preferences_defaults())
    config.update(
        {
            "optimization_pop_size": int(args.population_size),
            "optimization_generations": int(args.generations),
            "optimization_sensor_families_text": str(args.sensor_families),
            "optimization_scenarios_text": str(args.scenarios),
            "optimization_runtime_speed_scale": float(args.speed_scale),
            "optimization_fidelity_profile": str(
                ui_defaults.canonical_optimization_fidelity_profile(args.fidelity_profile)
            ),
            "optimization_controller_types_text": str(args.controller_types),
            "optimization_sensor_model_strict_mode": bool(args.strict_sensor_mode),
            "optimization_result_name": str(args.result_name or "parallel_profile"),
            "optimization_coevolve_material": bool(args.coevolve_material),
            "optimization_coevolve_controller": bool(args.coevolve_controller),
        }
    )
    return config


def _parse_workers(raw_workers):
    workers = []
    for token in str(raw_workers or "").split(","):
        text = str(token).strip()
        if not text:
            continue
        workers.append(max(1, int(float(text))))
    if not workers:
        raise ValueError("No worker counts were provided.")
    return sorted(set(workers))


def _load_payload(result_file):
    path = CONTROLLER_CONFIG_DIR / "optimization_results" / str(result_file)
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def profile_case(base_config, xml_rel, workers, repeat_idx):
    config = dict(base_config)
    config["optimization_parallel_workers"] = int(workers)

    result_prefix = f"parallel_profile_w{int(workers)}_r{int(repeat_idx)}"
    wall_start_s = float(time.perf_counter())
    run_rows = run_headless_optimization_batch(
        config,
        [xml_rel],
        result_prefix=result_prefix,
    )
    wall_s = float(max(0.0, time.perf_counter() - wall_start_s))

    if not run_rows:
        raise RuntimeError("Headless optimization runner returned no rows.")

    row = dict(run_rows[0])
    payload = _load_payload(row.get("result_file", ""))
    runtime_metrics = dict(payload.get("runtime_metrics", {}) or {})

    return {
        "workers": int(workers),
        "repeat": int(repeat_idx),
        "wall_s": float(wall_s),
        "best_fitness": _safe_float(row.get("best_fitness", float("-inf")), float("-inf")),
        "result_file": str(row.get("result_file", "") or ""),
        "runtime_metrics": runtime_metrics,
    }


def aggregate_worker_rows(rows):
    wall_values = [float(item["wall_s"]) for item in rows]
    run_wall_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("run_wall_s", 0.0))
        for item in rows
    ]
    candidate_eval_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("candidate_eval_wall_s_mean", 0.0))
        for item in rows
    ]
    candidate_wall_per_sim_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("candidate_wall_per_sim_s_mean", 0.0))
        for item in rows
    ]
    controller_compute_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("candidate_controller_compute_ms_mean", 0.0))
        for item in rows
    ]
    submit_overhead_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("parallel_submit_overhead_pct_of_run", 0.0))
        for item in rows
    ]
    preview_overhead_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("parallel_preview_overhead_pct_of_run", 0.0))
        for item in rows
    ]
    wait_share_values = [
        _safe_float(dict(item.get("runtime_metrics", {})).get("parallel_future_wait_share_pct_of_run", 0.0))
        for item in rows
    ]
    worker_error_counts = [
        int(dict(item.get("runtime_metrics", {})).get("worker_error_count", 0) or 0)
        for item in rows
    ]

    return {
        "workers": int(rows[0]["workers"]),
        "runs": int(len(rows)),
        "wall_s_mean": _safe_mean(wall_values),
        "wall_s_p95": _safe_p95(wall_values),
        "run_wall_s_mean": _safe_mean(run_wall_values),
        "candidate_eval_wall_s_mean": _safe_mean(candidate_eval_values),
        "candidate_wall_per_sim_s_mean": _safe_mean(candidate_wall_per_sim_values),
        "candidate_controller_compute_ms_mean": _safe_mean(controller_compute_values),
        "parallel_submit_overhead_pct_mean": _safe_mean(submit_overhead_values),
        "parallel_preview_overhead_pct_mean": _safe_mean(preview_overhead_values),
        "parallel_future_wait_share_pct_mean": _safe_mean(wait_share_values),
        "worker_error_count_total": int(sum(worker_error_counts)),
        "worker_error_ratio_mean": _safe_mean(
            [
                _safe_float(dict(item.get("runtime_metrics", {})).get("worker_error_ratio", 0.0))
                for item in rows
            ]
        ),
        "result_files": [str(item.get("result_file", "") or "") for item in rows],
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description="Profile process-parallel optimization overhead and scaling."
    )
    parser.add_argument(
        "--xml",
        type=str,
        default="",
        help="XML relative path under data/assets. Defaults to the first discoverable XML.",
    )
    parser.add_argument(
        "--workers",
        type=str,
        default="1,2,4,8",
        help="Comma-separated worker counts. Each value must divide population size.",
    )
    parser.add_argument("--population-size", type=int, default=8)
    parser.add_argument("--generations", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--speed-scale", type=float, default=12.0)
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default=str(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")),
        help="faithful, balanced, or throughput",
    )
    parser.add_argument("--sensor-families", type=str, default="N1")
    parser.add_argument("--scenarios", type=str, default="manual_hold")
    parser.add_argument("--controller-types", type=str, default="MPC")
    parser.add_argument(
        "--strict-sensor-mode",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable strict sensor model resolution checks.",
    )
    parser.add_argument(
        "--coevolve-material",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable material coevolution.",
    )
    parser.add_argument(
        "--coevolve-controller",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable controller coevolution.",
    )
    parser.add_argument("--result-name", type=str, default="parallel_profile")
    parser.add_argument(
        "--output",
        type=str,
        default="data/plots/model_validation_reports/parallel_optimization_profile_2026_04_04.json",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    xml_candidates = discover_optimizable_xmls()
    if not xml_candidates:
        raise RuntimeError("No optimization XMLs were discovered.")

    xml_rel = str(args.xml or xml_candidates[0]).strip()
    if xml_rel not in xml_candidates:
        raise ValueError(f"Unknown XML '{xml_rel}'.")

    workers = _parse_workers(args.workers)
    population_size = int(max(1, args.population_size))
    invalid = [w for w in workers if (population_size % int(w)) != 0]
    if invalid:
        raise ValueError(
            "Each worker count must divide population size exactly. "
            f"population_size={population_size}, invalid={invalid}"
        )

    repeats = int(max(1, args.repeats))
    base_config = _build_config(args)

    rows = []
    for worker_count in workers:
        for repeat_idx in range(1, repeats + 1):
            row = profile_case(base_config, xml_rel, worker_count, repeat_idx)
            rows.append(row)
            runtime_metrics = dict(row.get("runtime_metrics", {}) or {})
            print(
                "[parallel-profile] "
                f"workers={worker_count} repeat={repeat_idx} "
                f"wall={row['wall_s']:.3f}s "
                f"candidate_eval_mean={_safe_float(runtime_metrics.get('candidate_eval_wall_s_mean', 0.0)):.3f}s "
                f"worker_errors={int(runtime_metrics.get('worker_error_count', 0) or 0)}"
            )

    grouped = {}
    for row in rows:
        key = int(row["workers"])
        grouped.setdefault(key, []).append(row)

    worker_summaries = [aggregate_worker_rows(grouped[w]) for w in sorted(grouped.keys())]

    baseline_wall = 0.0
    if worker_summaries:
        baseline_wall = float(worker_summaries[0].get("wall_s_mean", 0.0))

    for summary in worker_summaries:
        wall_s = float(summary.get("wall_s_mean", 0.0))
        workers_n = int(summary.get("workers", 1) or 1)
        speedup = float(baseline_wall / wall_s) if wall_s > 1e-9 and baseline_wall > 0.0 else 0.0
        efficiency = float(speedup / float(max(1, workers_n)))
        summary["speedup_vs_min_worker"] = speedup
        summary["parallel_efficiency_vs_min_worker"] = efficiency

    dominant = "candidate_evaluation"
    if worker_summaries:
        first = dict(worker_summaries[0])
        submit_pct = float(first.get("parallel_submit_overhead_pct_mean", 0.0))
        if submit_pct > 20.0:
            dominant = "orchestration_submit"

    payload = {
        "created_at_epoch_s": float(time.time()),
        "xml": xml_rel,
        "config": {
            "population_size": int(population_size),
            "generations": int(base_config.get("optimization_generations", 1)),
            "repeats": int(repeats),
            "speed_scale": float(base_config.get("optimization_runtime_speed_scale", 1.0)),
            "fidelity_profile": str(base_config.get("optimization_fidelity_profile", "faithful")),
            "sensor_families": str(base_config.get("optimization_sensor_families_text", "")),
            "scenarios": str(base_config.get("optimization_scenarios_text", "")),
            "controller_types": str(base_config.get("optimization_controller_types_text", "")),
            "strict_sensor_mode": bool(base_config.get("optimization_sensor_model_strict_mode", True)),
        },
        "workers": [int(w) for w in workers],
        "worker_summaries": worker_summaries,
        "raw_runs": rows,
        "bottleneck_summary": {
            "dominant": str(dominant),
            "notes": [
                "candidate_eval_wall_s_mean tracks per-candidate runtime cost inside each worker",
                "parallel_submit_overhead_pct_mean tracks orchestration submit overhead",
                "parallel_future_wait_share_pct_mean tracks coordinator wait share while workers evaluate",
                "worker_error_ratio_mean must remain zero for valid optimization outcomes",
            ],
        },
    }

    output_path = Path(str(args.output)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"[parallel-profile] wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

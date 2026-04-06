"""Compatibility runtime-pipeline profiler backed by `profile_unified`.

Role in runtime architecture:
    Preserves the historical `profile_runtime_pipeline.py` entrypoint while
    delegating runtime measurements to the canonical unified profiler helpers.
Key collaborators:
    - `run.architecture.profile_unified`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
Invariants and safety constraints:
    - Preserve deterministic profiling behavior for fixed XML/scales.
    - Keep thread shutdown explicit (`state.mode = "quit"`).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from robot_grasp.ui.runtime.physics import PhysicsThread

import profile_unified as unified


def _parse_scales(csv_text: str) -> list[float]:
    scales: list[float] = []
    for token in str(csv_text or "").split(","):
        token = str(token).strip()
        if not token:
            continue
        scales.append(float(token))
    if not scales:
        raise ValueError("No speed scales provided.")
    return scales


def _resolve_xml(xml_arg: str) -> str:
    xml_candidates = unified.discover_xmls()
    if not xml_candidates:
        raise RuntimeError("No XML files discovered under data/assets.")
    xml_rel = str(xml_arg or xml_candidates[0]).strip()
    if xml_rel not in xml_candidates:
        raise ValueError(f"Unknown XML '{xml_rel}'.")
    return xml_rel


def _normalize_scale_payload(payload: dict) -> dict:
    out = dict(payload)
    sim_per_wall = float(out.get("avg_sim_per_wall", 0.0) or 0.0)
    out.setdefault("avg_sim_seconds_per_wall_second", sim_per_wall)
    out.setdefault(
        "avg_wall_seconds_per_sim_second",
        (1.0 / max(1e-9, sim_per_wall)) if sim_per_wall > 0.0 else 0.0,
    )
    out.setdefault("avg_compute_utilization_pct", float(out.get("avg_compute_util_pct", 0.0) or 0.0))
    out.setdefault("avg_optimization_effective_sim_rate", float(out.get("avg_effective_sim_rate", 0.0) or 0.0))
    out.setdefault("avg_controller_update_stride", float(out.get("avg_controller_stride", 1.0) or 1.0))
    out.setdefault("avg_controller_effective_rate_hz", float(out.get("avg_controller_rate_hz", 0.0) or 0.0))
    out.setdefault(
        "avg_controller_period_error_pct",
        float(out.get("avg_controller_period_err_pct", 0.0) or 0.0),
    )

    backlog = float(out.get("sample_queue_backlog", 0.0) or 0.0)
    out.setdefault("avg_sample_queue_backlog", backlog)
    out.setdefault("max_sample_queue_backlog", backlog)
    out.setdefault("sample_queue_drop_count", int(out.get("sample_queue_drop_count", 0) or 0))

    if "top_bottlenecks" not in out:
        stage_share = dict(out.get("stage_share_pct", {}) or {})
        ranked = sorted(stage_share.items(), key=lambda item: float(item[1]), reverse=True)
        out["top_bottlenecks"] = [
            {"stage": str(stage), "share_pct": float(share)}
            for stage, share in ranked[:6]
        ]
    return out


def parse_args() -> argparse.Namespace:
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
        default="",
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
    args = parse_args()

    xml_rel = _resolve_xml(str(args.xml or ""))
    scales = _parse_scales(str(args.scales))

    controller_type = str(args.controller_type or "PID").strip().upper() or "PID"
    if controller_type not in {"PID", "MPC"}:
        raise ValueError("--controller-type must be PID or MPC")

    state = unified._build_shared_state(
        xml_rel,
        controller_type=controller_type,
        # Keep telemetry publication enabled so runtime metrics are observable.
        headless=False,
        speed_scale=1.0,
        fidelity_profile=str(args.fidelity_profile or ""),
        controller_rate_hz=float(args.controller_rate_hz or 0.0),
    )

    worker = PhysicsThread(state)
    worker.daemon = True
    worker.start()

    try:
        unified._wait_for_runtime(state)

        results: list[dict] = []
        for scale in scales:
            measured = unified.profile_speed_scale(
                state,
                float(scale),
                warmup_s=float(args.warmup_wall_s),
                sample_s=float(args.sample_wall_s),
                poll_s=float(args.poll_s),
            )
            normalized = _normalize_scale_payload(measured)
            results.append(normalized)
            print(
                f"[runtime-profile] scale={normalized['speed_scale']:.2f} "
                f"loop_hz={normalized['avg_loop_hz']:.2f} "
                f"sim/wall={normalized['avg_sim_seconds_per_wall_second']:.2f} "
                f"eff={normalized['avg_speed_efficiency']:.3f}"
            )
    finally:
        with state.lock:
            state.mode = "quit"
        worker.join(timeout=5.0)

    payload = {
        "created_at_epoch_s": float(time.time()),
        "xml": str(xml_rel),
        "controller_type": str(controller_type),
        "controller_rate_hz": float(getattr(state, "controller_sampling_rate_hz", 0.0)),
        "fidelity_profile": str(getattr(state, "optimization_fidelity_profile", "")),
        "results": results,
    }
    output_path = Path(str(args.output)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"[runtime-profile] wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

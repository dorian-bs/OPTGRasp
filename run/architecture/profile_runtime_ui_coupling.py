"""Compatibility UI-coupling profiler backed by `profile_unified`.

Role in runtime architecture:
    Preserves the historical `profile_runtime_ui_coupling.py` entrypoint while
    delegating sampling logic to the canonical unified profiler helpers.
Key collaborators:
    - `run.architecture.profile_unified`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
Invariants and safety constraints:
    - Keep UI/physics shared-state interactions lock-safe.
    - Keep variant ordering deterministic for artifact comparisons.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from robot_grasp.ui.runtime.physics import PhysicsThread

import profile_unified as unified


def _resolve_xml(xml_arg: str) -> str:
    xml_candidates = unified.discover_xmls()
    if not xml_candidates:
        raise RuntimeError("No XML files discovered under data/assets.")
    xml_rel = str(xml_arg or xml_candidates[0]).strip()
    if xml_rel not in xml_candidates:
        raise ValueError(f"Unknown XML '{xml_rel}'.")
    return xml_rel


def _normalize_variant_payload(payload: dict, variant_name: str) -> dict:
    out = dict(payload)
    out["variant"] = str(variant_name)

    sim_per_wall = float(out.get("avg_sim_per_wall", 0.0) or 0.0)
    out.setdefault("avg_sim_seconds_per_wall_second", sim_per_wall)
    out.setdefault("avg_compute_utilization_pct", float(out.get("avg_compute_util_pct", 0.0) or 0.0))

    out.setdefault("avg_sample_queue_backlog", float(out.get("avg_queue_backlog", 0.0) or 0.0))
    out.setdefault("max_sample_queue_backlog", float(out.get("max_queue_backlog", 0.0) or 0.0))
    out.setdefault("sample_queue_drop_count", int(out.get("queue_drop_count", 0) or 0))
    return out


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Profile runtime sensitivity to UI/render coupling.")
    parser.add_argument("--xml", type=str, default="", help="XML relative path under data/assets.")
    parser.add_argument("--scale", type=float, default=15.0, help="Optimization speed scale.")
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default="",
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
    args = parse_args()

    xml_rel = _resolve_xml(str(args.xml or ""))
    controller_type = str(args.controller_type or "MPC").strip().upper()
    if controller_type not in {"PID", "MPC"}:
        raise ValueError("--controller-type must be PID or MPC")

    state = unified._build_shared_state(
        xml_rel,
        controller_type=controller_type,
        headless=False,
        speed_scale=float(args.scale),
        fidelity_profile=str(args.fidelity_profile or ""),
        controller_rate_hz=float(args.controller_rate_hz or 0.0),
    )

    worker = PhysicsThread(state)
    worker.daemon = True
    worker.start()

    variants = [
        {"name": "physics_headless_no_render", "headless_no_render": True, "ui_mode": "none"},
        {"name": "render_no_ui_consumer", "headless_no_render": False, "ui_mode": "none"},
        {"name": "render_ui_drain_only", "headless_no_render": False, "ui_mode": "drain"},
        {"name": "render_ui_drain_and_materialize", "headless_no_render": False, "ui_mode": "materialize"},
    ]

    try:
        unified._wait_for_runtime(state)

        results: list[dict] = []
        for variant in variants:
            measured = unified.profile_ui_coupling(
                state,
                scale=float(args.scale),
                fidelity_profile=str(args.fidelity_profile or ""),
                headless_no_render=bool(variant["headless_no_render"]),
                ui_mode=str(variant["ui_mode"]),
                ui_update_hz=float(args.ui_update_hz),
                warmup_s=float(args.warmup_wall_s),
                sample_s=float(args.sample_wall_s),
                poll_s=float(args.poll_s),
            )
            normalized = _normalize_variant_payload(measured, str(variant["name"]))
            results.append(normalized)
            print(
                f"[ui-coupling] variant={normalized['variant']} "
                f"sim/wall={normalized['avg_sim_seconds_per_wall_second']:.2f} "
                f"queue_drop={normalized['sample_queue_drop_count']} "
                f"ui_work_ms={normalized['ui_avg_work_ms']:.3f}"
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
        "speed_scale": float(args.scale),
        "fidelity_profile": str(getattr(state, "optimization_fidelity_profile", "")),
        "results": results,
    }

    output_path = Path(str(args.output)).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"[ui-coupling] wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

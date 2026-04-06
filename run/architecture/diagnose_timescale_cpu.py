"""Compatibility CPU-timescale diagnosis backed by `profile_unified`.

Role in runtime architecture:
    Preserves the historical `diagnose_timescale_cpu.py` entrypoint while
    delegating CPU/sim/wall measurements to unified profiling helpers.
Key collaborators:
    - `run.architecture.profile_unified`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
Invariants and safety constraints:
    - Keep scenario reset explicit between scale samples.
    - Keep diagnostics deterministic for fixed XML/scales.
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Diagnose CPU usage invariance across optimization speed scales."
    )
    parser.add_argument("--xml", type=str, default="", help="XML relative path under data/assets.")
    parser.add_argument("--scales", type=str, default="1,2,4,8,15")
    parser.add_argument("--warmup-s", type=float, default=1.5)
    parser.add_argument("--measure-s", type=float, default=5.0)
    parser.add_argument("--headless-scale", type=float, default=15.0)
    parser.add_argument("--controller", type=str, default="PID", help="PID or MPC")
    parser.add_argument(
        "--fidelity-profile",
        type=str,
        default="faithful",
        help="Optimization runtime fidelity profile.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/plots/model_validation_reports/timescale_cpu_diagnosis.json",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    xml_rel = _resolve_xml(str(args.xml or ""))
    scales = _parse_scales(str(args.scales or ""))

    controller = str(args.controller or "PID").strip().upper()
    if controller not in {"PID", "MPC"}:
        raise ValueError("--controller must be PID or MPC")

    state = unified._build_shared_state(
        xml_rel,
        controller_type=controller,
        headless=False,
        speed_scale=1.0,
        fidelity_profile=str(args.fidelity_profile or "faithful"),
    )

    worker = PhysicsThread(state)
    worker.daemon = True
    worker.start()

    try:
        unified._wait_for_runtime(state)
        print(f"[diag] Runtime started for XML: {xml_rel}")

        results: list[dict] = []
        for scale in scales:
            row = unified.measure_cpu_at_scale(
                state,
                float(scale),
                warmup_s=float(args.warmup_s),
                measure_s=float(args.measure_s),
            )
            results.append(row)
            print(
                f"[diag] scale={scale:.1f}x "
                f"sim/wall={row['sim_per_wall']:.2f} "
                f"cpu/wall={row['cpu_per_wall']:.3f} "
                f"cpu_util={row['cpu_util_pct']:.1f}%"
            )

        with state.lock:
            state.headless_no_render = True

        headless_row = unified.measure_cpu_at_scale(
            state,
            float(args.headless_scale),
            warmup_s=float(args.warmup_s),
            measure_s=float(args.measure_s),
        )
        headless_row["label"] = "headless_no_render"
        results.append(headless_row)
        print(
            f"[diag] headless scale={float(args.headless_scale):.1f}x "
            f"sim/wall={headless_row['sim_per_wall']:.2f} "
            f"cpu/wall={headless_row['cpu_per_wall']:.3f}"
        )
    finally:
        with state.lock:
            state.mode = "quit"
        worker.join(timeout=5.0)

    payload = {
        "created_at_epoch_s": float(time.time()),
        "xml": str(xml_rel),
        "controller": str(controller),
        "fidelity_profile": str(getattr(state, "optimization_fidelity_profile", "")),
        "results": results,
    }

    out_path = Path(str(args.output)).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"[diag] wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

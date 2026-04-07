"""Sensor family side-by-side comparison profiler.

Role in runtime architecture:
    Measures stage timings (especially the 'observe' stage) for each
    sensor family (ideal, P1, N1) to identify sensing-model cost
    differences.  A2 is attempted but gracefully skipped if the
    surrogate artifact is missing.
Key collaborators:
    - _measure_stages.collect_stage_timings, aggregate_stage_timings
    - _profiler_utils.build_shared_state
Invariants and safety constraints:
    - Each sensor family run creates a fresh SharedState and PhysicsThread.
    - Does not modify persistent sensor preferences.
"""
from __future__ import annotations

import sys

from _measure_stages import collect_stage_timings, aggregate_stage_timings


_DEFAULT_FAMILIES = ["ideal", "P1", "N1", "A2"]

_SENSOR_CHANNELS = ("tactile_left_tip", "tactile_right_tip")


def _overrides_for_family(family: str) -> dict:
    """Build sensor_model_overrides dict for the given family."""
    return {ch: {"model": family, "channel": 0} for ch in _SENSOR_CHANNELS}


def compare_sensor_families(
    xml_rel: str,
    families: list[str] | None = None,
    warmup_s: float = 3.0,
    sample_s: float = 5.0,
    poll_s: float = 0.08,
    *,
    controller_type: str = "PID",
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
) -> dict:
    """Run stage timings for each sensor family and compare observe cost."""
    families = families or list(_DEFAULT_FAMILIES)

    per_family: dict[str, dict] = {}
    skipped: list[str] = []

    for family in families:
        overrides = _overrides_for_family(family)
        try:
            snapshots = collect_stage_timings(
                xml_rel,
                warmup_s=warmup_s,
                sample_s=sample_s,
                poll_s=poll_s,
                controller_type=controller_type,
                speed_scale=speed_scale,
                fidelity_profile=fidelity_profile,
                sensor_model_overrides=overrides,
            )
            agg = aggregate_stage_timings(snapshots)
            if not agg:
                print(f"  [sensor] {family}: no data collected, skipping", file=sys.stderr)
                skipped.append(family)
                continue

            per_family[family] = {
                "aggregate": agg,
                "observe_ms": float(agg.get("stage_means_ms", {}).get("observe", 0.0)),
                "observe_share_pct": float(agg.get("stage_share_pct", {}).get("observe", 0.0)),
                "loop_rate_hz": float(agg.get("loop_rate_hz", 0.0)),
                "snapshot_count": len(snapshots),
            }
            print(
                f"  [sensor] {family}: observe={per_family[family]['observe_ms']:.3f}ms "
                f"loop={per_family[family]['loop_rate_hz']:.0f}Hz"
            )
        except Exception as exc:
            print(f"  [sensor] {family}: failed ({exc}), skipping", file=sys.stderr)
            skipped.append(family)

    # Cost ranking
    ranking = sorted(
        [
            {
                "family": f,
                "observe_ms": d["observe_ms"],
                "observe_share_pct": d["observe_share_pct"],
                "loop_rate_hz": d["loop_rate_hz"],
            }
            for f, d in per_family.items()
        ],
        key=lambda x: -x["observe_ms"],
    )

    return {
        "families_tested": list(per_family.keys()),
        "families_skipped": skipped,
        "per_family": per_family,
        "observe_cost_ranking": ranking,
    }

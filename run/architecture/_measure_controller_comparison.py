"""PID vs MPC controller comparison profiler.

Role in runtime architecture:
    Measures stage timings for PID and MPC controllers side-by-side to
    quantify controller_advance cost and MPC QP solver overhead.
Key collaborators:
    - _measure_stages.collect_stage_timings, aggregate_stage_timings
    - _profiler_utils.build_shared_state
Invariants and safety constraints:
    - Each controller run creates a fresh SharedState and PhysicsThread.
    - MPC horizon and rate are configurable.
"""
from __future__ import annotations

from _measure_stages import collect_stage_timings, aggregate_stage_timings


def compare_controllers(
    xml_rel: str,
    warmup_s: float = 3.0,
    sample_s: float = 5.0,
    poll_s: float = 0.08,
    *,
    pid_rate_hz: float = 75.0,
    mpc_rate_hz: float = 50.0,
    mpc_horizon: int = 12,
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
) -> dict:
    """Run stage timings for PID and MPC then compare controller_advance cost."""
    results: dict = {}

    for ctrl_type, rate_hz in [("PID", pid_rate_hz), ("MPC", mpc_rate_hz)]:
        snapshots = collect_stage_timings(
            xml_rel,
            warmup_s=warmup_s,
            sample_s=sample_s,
            poll_s=poll_s,
            controller_type=ctrl_type,
            speed_scale=speed_scale,
            fidelity_profile=fidelity_profile,
            controller_rate_hz=rate_hz,
        )
        agg = aggregate_stage_timings(snapshots)
        advance_ms = float(agg.get("stage_means_ms", {}).get("controller_advance", 0.0))
        advance_share = float(agg.get("stage_share_pct", {}).get("controller_advance", 0.0))
        loop_hz = float(agg.get("loop_rate_hz", 0.0))

        entry = {
            "aggregate": agg,
            "controller_advance_ms": advance_ms,
            "controller_advance_share_pct": advance_share,
            "loop_rate_hz": loop_hz,
            "snapshot_count": len(snapshots),
        }
        if ctrl_type == "MPC":
            entry["mpc_horizon"] = mpc_horizon
            entry["mpc_rate_hz"] = mpc_rate_hz
        else:
            entry["pid_rate_hz"] = pid_rate_hz

        results[ctrl_type.lower()] = entry
        print(
            f"  [controller] {ctrl_type}: advance={advance_ms:.3f}ms "
            f"share={advance_share:.1f}% loop={loop_hz:.0f}Hz"
        )

    pid_advance = results.get("pid", {}).get("controller_advance_ms", 0.0)
    mpc_advance = results.get("mpc", {}).get("controller_advance_ms", 0.0)
    overhead_factor = (
        mpc_advance / max(1e-6, pid_advance) if pid_advance > 0 else 0.0
    )
    pid_loop = results.get("pid", {}).get("loop_rate_hz", 0.0)
    mpc_loop = results.get("mpc", {}).get("loop_rate_hz", 0.0)

    results["overhead_factor"] = round(overhead_factor, 2)
    results["loop_rate_delta_hz"] = round(mpc_loop - pid_loop, 2)

    return results

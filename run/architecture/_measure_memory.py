"""Memory and GC pressure profiler for the physics loop.

Role in runtime architecture:
    Tracks resident set size (RSS) and garbage collection statistics
    during physics loop execution to identify memory growth and GC jitter.
Key collaborators:
    - _profiler_utils.build_shared_state, wait_for_runtime
    - robot_grasp.ui.runtime.physics.PhysicsThread
Invariants and safety constraints:
    - Read-only measurement; does not alter runtime behaviour.
    - Uses resource.getrusage (POSIX) for RSS tracking.
"""
from __future__ import annotations

import gc
import platform
import resource
import time

from _profiler_utils import build_shared_state, wait_for_runtime
from robot_grasp.ui.runtime.physics import PhysicsThread


def _rss_mb() -> float:
    """Current process RSS in megabytes."""
    usage = resource.getrusage(resource.RUSAGE_SELF)
    # macOS reports in bytes, Linux in kilobytes
    if platform.system() == "Darwin":
        return usage.ru_maxrss / (1024.0 * 1024.0)
    return usage.ru_maxrss / 1024.0


def profile_memory(
    xml_rel: str,
    warmup_s: float = 3.0,
    sample_s: float = 8.0,
    poll_s: float = 0.1,
    *,
    controller_type: str = "PID",
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
) -> dict:
    """Track RSS and GC stats during physics loop execution."""
    state = build_shared_state(
        xml_rel,
        controller_type=controller_type,
        speed_scale=speed_scale,
        fidelity_profile=fidelity_profile,
    )
    thread = PhysicsThread(state)
    thread.daemon = True
    thread.start()

    try:
        wait_for_runtime(state)

        # Baseline before warmup
        gc.collect()
        gc_before = [dict(g) for g in gc.get_stats()]
        rss_baseline = _rss_mb()

        time.sleep(warmup_s)

        rss_samples: list[float] = []
        gc_snapshots: list[list[dict]] = []
        deadline = time.perf_counter() + sample_s
        while time.perf_counter() < deadline:
            rss_samples.append(_rss_mb())
            gc_snapshots.append([dict(g) for g in gc.get_stats()])
            time.sleep(poll_s)

        gc_after = [dict(g) for g in gc.get_stats()]
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)

    rss_peak = max(rss_samples) if rss_samples else rss_baseline
    rss_delta = rss_peak - rss_baseline

    # GC collections during measurement
    gc_collections = [0, 0, 0]
    for gen_idx in range(min(3, len(gc_before), len(gc_after))):
        gc_collections[gen_idx] = int(
            gc_after[gen_idx].get("collections", 0)
            - gc_before[gen_idx].get("collections", 0)
        )

    total_gc = sum(gc_collections)
    gc_freq = float(total_gc) / max(0.01, sample_s)

    return {
        "rss_baseline_mb": round(rss_baseline, 2),
        "rss_peak_mb": round(rss_peak, 2),
        "rss_delta_mb": round(rss_delta, 2),
        "rss_samples_mb": [round(r, 2) for r in rss_samples],
        "gc_gen0_collections": gc_collections[0],
        "gc_gen1_collections": gc_collections[1],
        "gc_gen2_collections": gc_collections[2],
        "gc_total_collections": total_gc,
        "gc_frequency_per_s": round(gc_freq, 2),
        "poll_count": len(rss_samples),
        "sample_s": sample_s,
    }

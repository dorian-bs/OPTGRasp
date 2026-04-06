# Prompt 3 — Pacing Adaptive Sleep

## Priority: P1 | Risk: Medium | Target: 15.2% stage share

## Context

Read the shared context first:
- `docs/reference/20_programs/runtime-render-telemetry-optimization-pack-2026-04-06/shared-context.md`

## Problem

`_apply_optimization_runtime_pacing()` accounts for 15.2% of the loop when
active. The function uses a fixed `time.sleep()` quantum to throttle the
physics loop to the requested sim-time pace. Current implementation sleeps
until `target_wall_time`, but coarse sleep granularity causes jitter:
- macOS `time.sleep()` resolution is ~1 ms.
- Target inter-step interval is ~10.4 ms (96 Hz).
- Overshooting by 0.5 ms per step wastes 5% throughput.

## Objective

Reduce pacing jitter while preserving the deterministic sim/wall ratio.

## Implementation

Target file: `src/robot_grasp/ui/runtime/physics/mixins/loop.py`

1. Replace single `time.sleep(remaining)` with descending-quantum approach:
   ```python
   def _sleep_until(self, target_wall: float) -> None:
       remaining = target_wall - time.perf_counter()
       if remaining <= 0:
           return
       # Coarse phase: sleep in chunks, leaving 1.5 ms for spin
       if remaining > 0.002:
           time.sleep(remaining - 0.0015)
       # Fine phase: busy-wait the last microseconds
       while time.perf_counter() < target_wall:
           pass
   ```
2. Wire `_sleep_until()` into `_apply_optimization_runtime_pacing()`.
3. Log a structured event when pacing overshoot exceeds 2 ms (rare,
   indicates system load issue).

## Constraints

- sim/wall ratio must remain 1.00 ± 0.02 in profiling runs.
- Must NOT busy-wait for more than 2 ms — the coarse sleep phase is
  mandatory to avoid CPU saturation.
- Existing `optimization_pace_factor` semantics must be preserved.
- Must remain correct on macOS, Linux, Windows (sleep resolution differs).

## Expected Impact

Pacing jitter reduces from ~1 ms to ~10 us. Stage share drops from 15.2%
to ~14% (limited improvement because most of the time IS legitimate sleep).
Primary benefit is determinism, not throughput.

## Validation

```bash
python -m pytest src/tests/test_runtime_sample_queue.py -q
python run/architecture/profile_unified.py --suite headless --duration 15 --warmup 5
```

Verify: sim/wall ratio remains 1.00, jitter std dev decreases in stage
timing distribution.

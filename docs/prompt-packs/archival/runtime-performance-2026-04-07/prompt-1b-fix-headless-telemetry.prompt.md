---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, performance, telemetry, headless]
decision: 1b
---

# Prompt 1B — Fix Headless Telemetry Gap

## Prompt Text

You are executing runtime performance optimization batch 1B.

Objective:
- Ensure `debug_info["runtime_perf"]` is published in headless+optimization mode.
- Eliminate sample queue drops caused by the telemetry gap.

Mandatory context:
- Read `prompt-packs/runtime-performance-2026-04-07/shared-context.md` first.
- Read `src/robot_grasp/ui/runtime/physics/mixins/loop.py` fully (especially the headless optimization fast-path at lines 416-480 and full debug dict construction at lines 691-813).
- Read `src/robot_grasp/ui/runtime/physics/thread.py` (especially `_record_runtime_perf`).

Primary scope:
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (MODIFY)

## Problem Analysis

When `headless_no_render=True` AND `optimization_running=True`, the
`_append_plot_and_debug` method takes the fast-path (lines 416-480) which
publishes only minimal debug fields:
- `sim_time_s`, `target_force`, `smart_force`, `ideal_force`, `grip_cmd`

Critically, it does NOT include `runtime_perf` in the debug payload.  This means:
- All profiler scripts that poll `debug_info["runtime_perf"]` get empty dicts
- The headless variant reports 0 Hz loop rate and 0.0 sim/wall
- 12,214 sample queue drops occur in 8 seconds because the queue is never drained

This is a telemetry bug, not an intentional optimisation.

## Implementation Plan

### Step 1: Add runtime_perf to the headless fast-path

In the headless optimization fast-path (lines ~460-475 of `loop.py`), after the
minimal debug payload is constructed, add:

```python
runtime_perf_snapshot = getattr(self, "_runtime_perf_snapshot", None)
if runtime_perf_snapshot:
    debug_payload["runtime_perf"] = dict(runtime_perf_snapshot)
```

This is a single dict copy — negligible cost.

### Step 2: Add derived metrics to headless path

Also merge the `_runtime_derived_metrics()` output into the headless debug payload.
This provides `controller_effective_rate_hz`, `optimization_speed_efficiency`, etc.
that the profiler scripts also consume from `debug_info`.

### Step 3: Preserve the runtime_perf_snapshot on SharedState

Ensure `state.runtime_perf_snapshot = dict(runtime_perf_snapshot)` is also set
in the headless path (currently only done in the full debug path at line 825).

## Validation

```bash
# Tests must pass
python -m pytest src/tests/ -q --tb=short

# Run profiler with headless+optimization variant
python run/architecture/profilers/profile_unified.py --suite ui --duration 5 --warmup 2 --skip-dearpygui

# Verify: headless variant now shows non-zero loop_hz and 0 queue drops
```

Expected outcome: headless_no_render variant reports correct loop_hz/sim_wall;
queue drops go from 12,214 to 0.

## Deliverables

1. Modified headless fast-path in `_append_plot_and_debug` with runtime_perf
2. Derived metrics included in headless debug payload
3. Zero queue drops in headless profiling variant

## Checkpoint Summary Format

Report:
- Files modified with line counts.
- Before/after headless variant: loop_hz, sim_wall, queue_drops.
- Test results: total passed, failed.

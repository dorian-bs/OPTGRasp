---
type: program-pack
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [performance, optimization, runtime, profiling, render, mpc, sensor]
scope: runtime-performance
---

# Runtime Performance Optimization — Prompt Pack 2026-04-07

## Goal

Apply targeted performance improvements to the OPT physics loop based on
findings from the overhauled unified profiler (`profile_unified.py --suite full`).

**Product intent**: Reduce non-essential compute in the physics loop to maximise
simulation throughput for optimization workloads, while preserving sensing and
control realism as required by CLAUDE.md invariant #1.

## Problem Statement

### Current Performance Profile

| Metric | Value |
|--------|-------|
| Physics loop rate (PID, 1x) | 96 Hz |
| Compute utilisation (1x) | 18.7% |
| Top compute bottleneck | `render` at 10.4% (1.09 ms) |
| MPC controller_advance | 6.51 ms (303.7x PID) |
| MPC loop rate | 50 Hz vs 75 Hz PID |
| Sensor observe cost range | ideal 0.05 ms → A2 0.20 ms (4x) |
| Memory delta (8s run) | +0.7 MB (stable) |
| GC frequency | 0.5/s (Gen0 only, negligible) |
| Headless no-render telemetry | debug_info not published → 12,214 queue drops |
| Speed scaling efficiency | 100% up to 15x (no saturation) |

### Key Bottlenecks

1. **Render stage (10.4%)**: `mjr_readPixels` (0.80s cumulative) + `mjr_render` (0.36s) dominate
   even when rendering is not visually consumed during optimization.
2. **MPC solver cost (32.8% of MPC loop)**: CasADi QP solve at 6.5 ms per advance, dropping
   loop rate from 75 Hz to 50 Hz.  This is 303.7x PID overhead.
3. **Headless telemetry gap**: When `headless_no_render=True` and `optimization_running=True`,
   the physics loop skips `debug_info` publication entirely. This breaks profiler telemetry
   and causes massive queue drops (12,214 in 8s).
4. **Observe stage scaling with sensor complexity**: A2 surrogate observe is 4x ideal.
   During optimization with many candidate evaluations, this compounds.

### Why This Matters

The optimization loop evaluates hundreds of candidates, each running the full physics pipeline.
Every millisecond saved per loop iteration multiplies across `pop_size × generations × scenarios`.
At the measured 96 Hz loop rate with PID, the loop budget is ~10.4 ms. The render stage alone
wastes 1.09 ms (10.5%) on pixel readback that optimization never uses.

## Execution Order

**Prompts 1A and 1B are independent and should run as 2 parallel agents.**
Prompt 2A runs after Phase 1. Prompt 3A runs last.

```
        +-- 1A (render stage optimization) --+
START --+                                     +-- 2A (MPC solver optimization) --+-- 3A (validation) -- DONE
        +-- 1B (headless telemetry fix)      --+
```

| Order | Prompt | Parallel Group | Title | Key Deliverable |
|-------|--------|---------------|-------|-----------------|
| 1 | [1A](prompt-1a-optimize-render-stage.prompt.md) | **Group 1** | Optimize Render Stage | Skip pixel readback in optimization mode |
| 1 | [1B](prompt-1b-fix-headless-telemetry.prompt.md) | **Group 1** | Fix Headless Telemetry Gap | Publish debug_info in headless+optimization mode |
| 2 | [2A](prompt-2a-optimize-mpc-solver.prompt.md) | **Group 2** (after 1) | Optimize MPC Solver Overhead | Reduce QP solve cost or increase stride efficiency |
| 3 | [3A](prompt-3a-validation-baseline.prompt.md) | **Group 3** (after all) | Validation + Regression Baseline | Re-run profiler, confirm improvements, save baseline |

### Optimal Agent Execution Plan

```
Phase 1 — Launch 2 agents simultaneously:
  Agent A: prompt-1a (modifies: PhysicsThread render/capture logic)
  Agent B: prompt-1b (modifies: PhysicsThread _append_plot_and_debug fast-path)

Phase 2 — After Phase 1 completes:
  Agent C: prompt-2a (modifies: MPC controller advance, possibly CasADi solver config)

Phase 3 — After ALL agents complete:
  Agent D: prompt-3a (read-only profiling + report regeneration)
```

**No file conflicts exist between agents in the same group.**

## Shared Context

All prompts must read [shared-context.md](shared-context.md) before starting.

## Key Files Touched

- `src/robot_grasp/ui/runtime/physics/thread.py` — render path, capture_frame gating
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` — _append_plot_and_debug fast-path
- `src/robot_grasp/robotics/control/mpc/` — MPC solver configuration, CasADi options
- `run/architecture/profilers/profile_unified.py` — profiler re-run for validation

## Dependencies

No new external dependencies required.

## Intentional Behavior Changes

1. **Render skipping in optimization mode**: When `optimization_running=True` and the frame
   is not needed, skip `mjr_readPixels` entirely. This changes the performance profile
   but not the physics/sensing output.
2. **Headless telemetry restoration**: Publish a minimal `debug_info` dict even in the
   headless+optimization fast-path. This changes telemetry availability but not simulation.
3. **MPC solver tuning**: Adjust QP solver tolerances or warm-start strategy for faster
   converge. This may change the exact numeric trajectory of MPC solutions but must stay
   within the documented force-output bounds (CLAUDE.md invariant #2).

## Validation Strategy

Each prompt includes focused validation commands. After all prompts complete:

```bash
# Full test suite — must match or exceed 430+ passes
python -m pytest src/tests/ -q --tb=short

# Performance validation — re-run profiler
python run/architecture/profilers/profile_unified.py --suite full --skip-dearpygui --duration 8 --warmup 3 --tag post-optimization

# Compare before/after
# Before: render=10.4%, MPC advance=6.5ms, headless drops=12214
# After:  render < 2%, MPC advance < 3ms, headless drops = 0
```

Pre-existing failures (4 in `test_optimization_fitness_components.py`) are known and unrelated.

---
type: reference
status: active
updated: 2026-05-03
tags: [performance, runtime, profiling, context]
---

# Shared Context For Runtime Performance Prompt Pack

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. `CLAUDE.md`
2. `docs/architecture.md` (runtime performance instrumentation section)
3. The specific files listed in each prompt's scope section

## Background

A comprehensive profiling run (`profile_unified.py --suite full`) identified
four actionable bottlenecks in the physics loop.  The profiling infrastructure
was overhauled to produce this data — see `run/architecture/` for the modular
profiler and `data/plots/performance_profile/latest/` for the full results.

## Profiling Results Summary

### Stage Breakdown (PID, 1x speed scale)

| Stage | Mean (ms) | Share (%) |
|-------|-----------|-----------|
| sleep | 6.154 | 58.9 |
| optimization_pace | 2.337 | 22.4 |
| render | 1.091 | 10.4 |
| observe | 0.449 | 4.3 |
| env_step | 0.100 | 1.0 |
| telemetry_publish | 0.099 | 0.9 |
| controller_advance | 0.057 | 0.5 |
| action_build | 0.052 | 0.5 |
| speed_scale | 0.050 | 0.5 |
| *other* | <0.05 | <0.5 |

### cProfile Hot Functions

| Function | Cumulative (s) | Notes |
|----------|---------------|-------|
| `mjr_readPixels` | 0.948 | Dominant render cost |
| `_get_observations` | 0.862 | Sensor observation pipeline |
| `mjr_render` | 0.208 | Graphics render |
| `_compute_force_observation` | 0.607 | Sensor force computation |
| `_append_plot_and_debug` | 0.461 | Telemetry publication |
| `_advance_controller_with_sim_time` | 0.245 | Controller advance |

### Controller Comparison

| Controller | Advance (ms) | Share (%) | Loop Hz |
|-----------|-------------|-----------|---------|
| PID | 0.021 | 0.2 | 75 |
| MPC | 6.506 | 32.8 | 50 |

MPC is 303.7x slower per advance. Loop drops from 75→50 Hz.

### Sensor Family Comparison

| Family | Observe (ms) | Loop Hz |
|--------|-------------|---------|
| ideal | 0.051 | 96 |
| N1 | 0.125 | 96 |
| P1 | 0.137 | 96 |
| A2 | 0.202 | 96 |

### Memory Profile

- RSS delta: +0.7 MB (stable, no leak)
- GC: 0.5/s, Gen0 only

### Headless Telemetry Bug

When `headless_no_render=True` AND `optimization_running=True`, the
`_append_plot_and_debug` fast-path in `loop.py` publishes only minimal
`debug_info` with no `runtime_perf` sub-dict.  Profilers that poll
`debug_info["runtime_perf"]` get empty dicts → 0 Hz reported, 12,214
sample queue drops in 8 seconds.

## Key Source Files

### Physics Thread (render + telemetry)
- `src/robot_grasp/ui/runtime/physics/thread.py` (1033 lines)
  - Lines 1005-1015: `capture_frame()` call and render stage timing
  - Lines 837-1033: Full `run()` loop with stage timing
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (836 lines)
  - Lines 416-480: Headless optimization fast-path (skips debug_info)
  - Lines 691-813: Full debug dict construction with runtime_perf

### MPC Controller
- `src/robot_grasp/robotics/control/mpc/` — MPC solver implementation
- `src/robot_grasp/robotics/control/mpc/controller.py` — CasADi QP solver setup

### Profiling Infrastructure
- `run/architecture/profilers/profile_unified.py` — Orchestrator (300 lines)
- `run/architecture/_measure_*.py` — Measurement modules
- `run/architecture/_report_generator.py` — Report generation

### Full Profiling Output
- `data/plots/performance_profile/latest/unified_profile_results.json`
- `data/plots/performance_profile/latest/performance_report.md`

## Global Guardrails

1. **No realism reduction** in sensing/control for speed gains (CLAUDE.md #1).
2. **Force-control outputs must be bounded** with explicit fallback (CLAUDE.md #2).
3. **SharedState UI/physics interactions must be lock-safe** (CLAUDE.md #3).
4. **No new external dependencies**.
5. **Follow existing conventions** — module docstrings, structured logging.
6. **Minimize diff size** — targeted edits only.

## Validation Command Sets

Full test suite:
```bash
python -m pytest src/tests/ -q --tb=short
```

Profiler re-run:
```bash
python run/architecture/profilers/profile_unified.py --suite full --skip-dearpygui --duration 8 --warmup 3
```

Control/runtime tests:
```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
```

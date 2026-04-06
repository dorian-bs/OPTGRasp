# Runtime Execution Performance Review (2026-04-03)

Follow-up deep-dive (extended diagnostics + UI coupling analysis):

- `docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-deep-dive-2026-04-03.md`

## Scope

Objective: maximize optimization speed-scaling throughput with explicit focus on
MuJoCo stepping and controller compute, while preserving robust runtime behavior
and preparing for process-parallel candidate evaluation later.

Primary review targets:

- physics stepping path inside `PhysicsThread`
- controller update path (`PID`/`MPC`) and compute cadence
- stage-level execution limits at high optimization speed scales

## Profiling Artifacts

Profiler entrypoint:

- `run/architecture/profile_unified.py --suite scaling`

Baseline artifact (before refactor):

- `data/plots/model_validation_reports/runtime_pipeline_profile_pre_refactor_2026_04_03.json`

Post-refactor artifact (control + stepping focused):

- `data/plots/model_validation_reports/runtime_pipeline_profile_post_refactor_control_step_2026_04_03.json`

Runtime profile command used:

```bash
python run/architecture/profile_unified.py \
  --suite scaling \
  --xml pincer/two_finger/pincer_hanging.xml \
  --scales 1,2,4,8,12,15 \
  --warmup 0.8 \
  --duration 2.2 \
  --poll-s 0.05
```

## Implemented Refactor

### 1) MuJoCo stepping fast path

Changes:

- Added `PinchTaskEnv.step_physics(action=None, nstep=1)`.
- Updated `PhysicsThread._step_env_action(...)` to prefer `step_physics(..., nstep=control_steps)`.
- Kept fallback to legacy `env.step(...)` for compatibility in non-updated environments.

Why this matters:

- Before refactor, each internal substep called `env.step(action)`, which performed
  `_get_observations()` and fitness computation that were discarded in the runtime
  stepping loop.
- New path advances MuJoCo directly without redundant observation extraction per
  substep.

### 2) Optimization-time MPC compute decimation

Changes:

- Added `PhysicsThread._optimization_controller_stride(speed_scale, control_type)`.
- Policy:
  - PID: always stride `1`.
  - MPC: stride `max(1, round(speed_scale / 4.0))`.
- Controller is still simulation-time-coupled; only solve cadence is decimated at
  high speed scale.

Why this matters:

- High-scale optimization is throughput-bound; solving full MPC every simulated
  controller tick was a dominant limiter.
- Decimation preserves deterministic simulation-time scheduling while reducing
  solver pressure.

### 3) Expanded control/stepping diagnostics

Added debug telemetry fields used by profiling and runtime inspection:

- `controller_update_stride`
- `controller_effective_rate_hz`
- `controller_last_dt_s`
- `mujoco_sim_dt_s`
- `mujoco_control_steps_per_batch`
- `mujoco_batch_dt_s`

### 4) Hot-path allocation reduction

- In `_compute_gripper_commands`, MPC now receives scalar target directly rather
  than rebuilding a Python list horizon each update.

## Throughput Results (Simulated Seconds / Wall Second)

| Speed Scale | Pre | Post | Gain |
| --- | ---: | ---: | ---: |
| 1 | 1.99 | 2.19 | 1.10x |
| 2 | 2.45 | 3.50 | 1.43x |
| 4 | 3.74 | 8.50 | 2.27x |
| 8 | 4.45 | 10.25 | 2.30x |
| 12 | 4.66 | 15.22 | 3.26x |
| 15 | 4.58 | 18.04 | 3.94x |

High-scale aggregate (`8,12,15`) improved from `4.56` to `14.50` sim/wall (`3.18x`).

## Control and MuJoCo Stepping Cost Deltas

Per-loop stage cost comparison:

| Scale | Env Step ms (Pre) | Env Step ms (Post) | Env Ratio | Controller ms (Pre) | Controller ms (Post) | Controller Ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.356 | 0.098 | 0.07x | 1.745 | 1.984 | 1.14x |
| 2 | 2.146 | 0.141 | 0.07x | 2.447 | 2.985 | 1.22x |
| 4 | 3.856 | 0.207 | 0.05x | 4.391 | 4.400 | 1.00x |
| 8 | 7.427 | 0.402 | 0.05x | 8.591 | 4.926 | 0.57x |
| 12 | 11.605 | 0.589 | 0.05x | 13.347 | 4.943 | 0.37x |
| 15 | 14.742 | 0.746 | 0.05x | 16.994 | 4.693 | 0.28x |

Interpretation:

- MuJoCo stepping overhead per loop dropped to roughly `5-7%` of prior cost
  across measured scales due to direct stepping path.
- Controller cost is intentionally unchanged at low scale, then reduced strongly
  at high scale via MPC stride decimation.

## Controller Stride/Eff. Rate (Post)

| Scale | Avg Controller Stride | Effective Controller Rate (Hz) |
| --- | ---: | ---: |
| 1 | 1.00 | 50.00 |
| 2 | 1.00 | 50.00 |
| 4 | 1.00 | 50.00 |
| 8 | 2.00 | 25.00 |
| 12 | 3.00 | 16.67 |
| 15 | 4.00 | 12.50 |

## Execution-Rate Limits (Current)

At `x15`:

Pre-refactor top stages:

1. `controller_advance`: `47.48%`
2. `env_step`: `41.19%`
3. `observe`: `7.52%`

Post-refactor top stages:

1. `controller_advance`: `50.42%`
2. `observe`: `29.10%`
3. `env_step`: `8.01%`

Key point:

- The stepping bottleneck has been substantially reduced.
- The remaining dominant constraint is controller compute (especially MPC solve)
  plus force-observation assembly.

## Parallelization Readiness Impact

This refactor improves future worker-pool scalability:

- Faster per-worker MuJoCo stepping reduces per-candidate wall cost.
- Explicit controller stride diagnostics make fidelity/performance policies
  measurable and tunable per worker tier.
- Existing queue-based telemetry separation still supports single-UI-run
  visualization while background workers stream scalar metrics only.

## Runtime Metric Integrity Update (2026-04-03)

Observed issue in field usage:

- low speed scales could report efficiency significantly above 100%.
- controller lag could stay around ~1.5 at low scales, then drop near 1.0 only at high scales.

Root causes:

1. Runtime could free-run above requested speed scale at low scales (no strict pacing).
2. Controller cadence was compared against configured sampling period while MuJoCo batch dt remained quantized around a fixed legacy batch size.

Fixes applied:

1. Added optimization pacing sleep to track requested speed scale more faithfully.
2. Aligned `control_steps` to controller period (`round(controller_period / sim_dt)`) so low-scale controller dt quantization is reduced.
3. Updated throughput diagnostics to prefer runtime window throughput (`runtime_perf`) and keep EMA only as fallback.
4. Counted optimization pacing in idle share so compute-utilization remains interpretable.

Expected behavior after fix:

- efficiency should remain close to 100% at non-saturated scales.
- controller lag ratio should remain near 1.00 across low and high scales.

## Validation

Focused regression suite executed:

- `src/tests/test_optimization_runtime_speed_scale.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_pinch_task_xml_paths.py`

Status: `40 passed`.

## Next Iteration (Control + Stepping Focus)

1. Introduce MPC warm-start/state reuse enhancements to cut solve time further.
2. Add optimization-mode observation decimation for non-control diagnostics.
3. Add optional multi-rate controller policy profile (elite vs broad-search) for
   parallel evaluators.
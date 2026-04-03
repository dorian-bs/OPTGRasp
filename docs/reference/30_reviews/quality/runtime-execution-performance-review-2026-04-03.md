# Runtime Execution Performance Review (2026-04-03)

## Scope

Objective: maximize practical optimization speed scaling and prepare the runtime for future parallel batch evaluation (single UI visualization, multiple background evaluators).

Reviewed areas:

- physics step loop (`PhysicsThread`)
- optimization candidate evaluation loop
- physics -> UI telemetry data flow
- plot/update interaction with shared state locking

## Implemented Refactor

### 1. Decoupled telemetry publish path

Physics no longer appends every plot deque directly under shared lock on each publish tick.

New flow:

- physics thread publishes compact samples into `SharedState.runtime_sample_queue`
- UI thread drains queue and materializes plot buffers in one place
- queue is bounded and tracked (`runtime_sample_drop_count`)

Benefits:

- lower lock contention between physics and UI threads
- cleaner separation between simulation and visualization transport
- explicit bridge that can later be replaced by inter-process transport for parallel workers

### 2. Runtime instrumentation in physics loop

Added rolling stage-level performance instrumentation in the physics thread, exposed in debug payload as `runtime_perf`.

Tracked stages include:

- `observe`
- `controller_advance`
- `env_step`
- `telemetry_publish`
- `render`
- `sleep`
- scenario/control housekeeping stages

Reported metrics:

- loop rate
- average loop ms
- simulated-seconds per wall-second
- per-stage average ms
- per-stage share %

### 3. Headless optimization telemetry gating

When optimization is running in headless mode, queue sample payload construction is skipped because UI does not consume plot samples.

Result:

- no queue backlog growth in headless profiling runs
- reduced non-essential telemetry overhead during pure optimization evaluation

### 4. Buffer reset and initialization cleanup

- runtime queue is cleared on reset paths
- channel buffers are no longer zero-prefilled on env rebuild (empty bounded deques)

## Measurement Method

Profiler script:

- `run/architecture/profile_runtime_pipeline.py`

Output artifact:

- `data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03.json`

Execution profile:

- XML: `pincer/two_finger/pincer_hanging.xml`
- headless runtime
- speed scales: `1,2,4,8,12,15`
- warmup: 0.8s
- sample window: 2.2s

## Key Results

| Speed Scale | Avg Loop Hz | Sim s / Wall s | Speed Efficiency |
| --- | ---: | ---: | ---: |
| 1.0 | 101.96 | 1.99 | 2.00 |
| 2.0 | 113.37 | 2.40 | 2.93 |
| 4.0 | 89.92 | 3.79 | 1.94 |
| 8.0 | 53.04 | 4.23 | 1.08 |
| 12.0 | 34.91 | 4.40 | 0.68 |
| 15.0 | 28.09 | 4.88 | 0.56 |

Interpretation:

- Practical acceleration saturates around ~4-5 simulated seconds per wall second on this runtime path.
- Above about scale x8, additional slider increase mostly reduces efficiency rather than improving throughput proportionally.

## What Limits Execution Rate

At high scale (`x15`) stage share is dominated by:

1. `controller_advance`: 47.58%
2. `env_step`: 41.66%
3. `observe`: 6.93%
4. `telemetry_publish`: 0.92%
5. `sleep`: 1.28%

Conclusions:

- Primary bottlenecks are controller compute (notably MPC solve/update path) and MuJoCo stepping.
- UI/telemetry publish overhead is now small in headless optimization.
- Therefore, further speed-scale gains require reducing controller-step cost or reducing how often full controller solve is executed per simulated second during optimization.

## Data Movement Findings

Current state after refactor:

- physics writes compact sample payloads to queue
- UI materializes history buffers after draining queue
- queue is bounded, reset-safe, and measurable

Remaining interactive-mode cost:

- UI loop still performs list materialization/copies for plotting each frame from deques
- this is acceptable for current bounds, but will matter if history depth or channel count grows

## Parallelization-Ready Rework Plan

### Phase A: Runtime contract hardening (next)

1. Formalize sample schema object for queue transport.
2. Add explicit feature flags for optimization-time fidelity/performance tradeoffs.
3. Add deterministic timestamp + candidate-id fields on every sample/debug event.

### Phase B: Controller cost control (high impact)

1. Introduce optimization-only controller solve decimation policy (especially MPC).
2. Optionally use lower-fidelity controller mode for early generations, full fidelity for elites.
3. Add per-controller-type profiling split (PID vs MPC) in runtime instrumentation.

### Phase C: Parallel evaluator architecture

1. Move candidate evaluation to a worker pool (process-level isolation preferred).
2. Keep one visualization runtime in UI; workers stream scalar metrics only.
3. Use immutable candidate payloads and explicit baseline snapshots.
4. Aggregate best candidates centrally; UI subscribes to aggregate stream.

### Phase D: Plot/UI pipeline scaling

1. Keep UI as consumer-only for visualization queue.
2. Introduce decimated UI plotting cadence independent from physics publish cadence.
3. Add backpressure policy and drop telemetry by policy, never block physics.

## Regression Validation

Executed tests:

- `src/tests/test_optimization_runtime_speed_scale.py`
- `src/tests/test_runtime_sample_queue.py` (new)
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_scenario_force_target_sync.py`

Status: all passing.

## Summary

The refactor delivered:

- cleaner and safer simulation-to-UI data movement
- reproducible stage-level performance observability
- reduced non-essential headless telemetry overhead

The runtime is now better instrumented and structurally prepared for the next major step: process-parallel candidate evaluation with a single UI visualization channel.

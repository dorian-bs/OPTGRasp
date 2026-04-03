# Runtime Execution Performance Deep Dive (2026-04-03)

## Objective

Deliver a full execution-time investigation focused on:

- optimization speed-scale throughput limits
- control-update and MuJoCo stepping cost
- dataflow between physics runtime and UI graph/materialization paths
- concrete refactors that improve speed without breaking runtime behavior

## Executive Summary

Measured outcome after refactor and validation:

- practical ceiling remains around 15 sim-seconds / wall-second on this setup for MPC at 50 Hz
- faithful profile high-scale throughput improved from 12.06 to 14.12 sim/wall at scale 15 (+17.1%)
- balanced and throughput profiles remain near 15.05 to 15.29 sim/wall at high scales (already near their prior ceiling)
- in faithful mode, render coupling (not queue drain) is the dominant UI-side throughput penalty

Key limiters now:

1. controller_advance compute cost (especially MPC solve cadence in faithful profile)
2. observation assembly in the same hot path
3. render path in non-headless optimization runs

## Artifacts

### Pre-refactor baseline artifacts (MPC @ 50 Hz)

- data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_faithful_baseline.json
- data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_balanced_baseline.json
- data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_throughput_baseline.json

### Post-refactor comparable artifacts (MPC @ 50 Hz)

- data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_faithful_post_refactor_mpc50.json
- data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_balanced_post_refactor_mpc50.json
- data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_throughput_post_refactor_mpc50.json

### UI coupling artifacts

- data/plots/model_validation_reports/runtime_ui_coupling_profile_2026_04_03_scale15_mpc50_faithful.json
- data/plots/model_validation_reports/runtime_ui_coupling_profile_2026_04_03_scale20_mpc50_faithful.json
- data/plots/model_validation_reports/runtime_ui_coupling_profile_2026_04_03_scale20_mpc50_throughput.json

## Methodology

### Runtime pipeline profiling

Command pattern used (reproducible):

```bash
python run/architecture/profile_runtime_pipeline.py \
  --controller-type MPC \
  --controller-rate-hz 50 \
  --fidelity-profile faithful \
  --scales 1,2,4,8,12,15,20,30 \
  --output data/plots/model_validation_reports/runtime_pipeline_profile_2026_04_03_faithful_post_refactor_mpc50.json
```

Equivalent runs were executed for `balanced` and `throughput`.

### UI coupling profiling

Command pattern used:

```bash
python run/architecture/profile_runtime_ui_coupling.py \
  --controller-type MPC \
  --controller-rate-hz 50 \
  --fidelity-profile faithful \
  --scale 15 \
  --output data/plots/model_validation_reports/runtime_ui_coupling_profile_2026_04_03_scale15_mpc50_faithful.json
```

This profiler compares:

- physics_headless_no_render
- render_no_ui_consumer
- render_ui_drain_only
- render_ui_drain_and_materialize

## Findings

## 1) Throughput and efficiency by fidelity profile

### Faithful profile (most sensitive to controller compute)

- scale 12: 12.01 -> 12.02 sim/wall (no change)
- scale 15: 12.06 -> 14.12 sim/wall (+17.1%)

Interpretation:

- faithful profile benefits directly from control-path overhead reduction
- at scale 15, solver + observation are still the bottleneck, but less severe than baseline

### Balanced profile

- scale 15: 15.05 -> 15.05 sim/wall (flat)
- scale 20: 15.05 -> 15.05 sim/wall (flat)
- scale 30: 15.05 -> 15.05 sim/wall (flat)

Interpretation:

- balanced was already near the same practical ceiling due profile decimation behavior
- refactor reduces internal cost but does not materially move the capped throughput in this profile

### Throughput profile

- scale 15: 15.17 -> 15.26 sim/wall (+0.6%)
- scale 20: 15.20 -> 15.29 sim/wall (+0.6%)
- scale 30: 15.19 -> 15.18 sim/wall (flat)

Interpretation:

- throughput profile was already near hardware/loop ceiling for this setup
- small gain observed, no regression

## 2) Stage-level deltas in faithful scale 15

Absolute stage timing (ms per loop):

- controller_advance: 19.43 -> 16.93 (0.87x)
- observe: 3.15 -> 2.27 (0.72x)
- env_step: 0.91 -> 0.78 (0.86x)
- action_build: 0.37 -> 0.31 (0.82x)
- telemetry_publish: 0.41 -> 0.34 (0.84x)

Loop-level effect:

- avg_loop_ms: 24.94 -> 21.28
- loop_hz: 40.19 -> 47.08
- sim/wall: 12.06 -> 14.12

## 3) UI and graph coupling impact

### Faithful profile, scale 15

- headless no render: 12.575 sim/wall
- render, no UI consumer: 10.708 sim/wall
- render, drain only: 10.635 sim/wall
- render, drain + materialize: 10.713 sim/wall

Interpretation:

- render path is the primary UI-coupled throughput penalty in faithful mode
- queue drain/materialization overhead is relatively small compared to render cost
- no queue drops were observed in these runs

### Faithful profile, scale 20

- headless no render: 12.587 sim/wall
- render, no UI consumer: 10.563 sim/wall
- render, drain only: 10.439 sim/wall
- render, drain + materialize: 10.595 sim/wall

Interpretation:

- same pattern as scale 15
- render remains dominant overhead, queue remains healthy

### Throughput profile, scale 20

- headless no render: 15.139 sim/wall
- render, no UI consumer: 15.102 sim/wall
- render, drain only: 15.112 sim/wall
- render, drain + materialize: 15.098 sim/wall

Interpretation:

- in aggressive decimation profile, UI coupling is no longer a significant limiter
- profile policy itself dominates timing behavior

## Refactor Implemented

## 1) Optimization control-config fast path

File:

- src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py

Changes:

- introduced optimization control-config cache fast path in sync_controller_params
- avoided repeated heavy control parameter pushes per batch during optimization
- preserved dynamic updates for target/lift/mode values each batch
- invalidated cache safely on controller re-init/reset

Impact:

- reduced controller_advance absolute cost at high scale
- improved faithful throughput where full MPC cadence is retained

## 2) Pacing guard under under-target measured throughput

File:

- src/robot_grasp/ui/runtime/physics/thread.py

Changes:

- pacing now skips corrective sleep when recent measured runtime throughput is already below requested scale
- pacing anchors are rebased in that case to avoid stale overshoot debt throttling

Impact:

- prevents avoidable pacing sleeps in compute-bound conditions

## 3) Sensor-noise hot-path snapshotting

File:

- src/robot_grasp/ui/runtime/physics/mixins/sensor.py

Changes:

- noise component config and timing are computed once per observation pass
- per-channel noise function now accepts precomputed snapshots

Impact:

- removed repeated lock/config work per tactile channel

## 4) Scenario tuning lookup copy reduction

File:

- src/robot_grasp/ui/runtime/physics/mixins/loop.py

Changes:

- removed repeated dict copies in scenario runtime tuning lookup path

Impact:

- reduced per-call allocation overhead in scenario sync helpers

## 5) Profiling tooling upgrades

Files:

- run/architecture/profile_runtime_pipeline.py
- run/architecture/profile_runtime_ui_coupling.py

Changes:

- added explicit `--controller-type` and `--controller-rate-hz` overrides for reproducible comparisons
- added dedicated UI-coupling profiler to isolate render vs queue/materialization effects

## Validation

Regression suite executed:

```bash
python -m pytest \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_runtime_sample_queue.py \
  src/tests/test_mpc_controller.py
```

Status:

- 44 passed

## Constraints and Limits Remaining

1. In faithful MPC mode, controller_advance and observe remain dominant as scale approaches 15.
2. In non-headless optimization, render cost is the largest UI-coupled penalty for faithful profile.
3. Speed scales beyond about 15 remain efficiency-dropping in this hardware/profile setup.

## Recommended Next Rework (for complex step/dataflow redesign)

1. Split control sync into explicit static/dynamic channels with versioned state snapshots (single lock acquisition per batch).
2. Decouple render cadence from simulation cadence with explicit max render FPS policy in optimization mode.
3. Promote observation and force-model assembly to a staged pipeline with optional downsampled diagnostics branch.
4. Introduce a lock-minimized runtime data bus (immutable sample structs + ring buffer with sequence IDs).
5. Add optional parallel candidate-evaluation workers with per-worker fidelity profiles and scalar-only telemetry.

These changes are now informed by measured bottlenecks instead of assumptions.

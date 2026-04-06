---
type: guide
status: active
updated: 2026-04-05
tags: [usage, optimization, validation]
---

# Optimization and Validation

This page documents the production optimization and model-validation workflows currently available in OPT.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [Getting Started](./getting-started.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Control Modeling](./control-modeling.md) · [Sensor Modeling](./sensor-modeling.md) · [Test Coverage Map](./test-coverage-map.md)

## Workflow Overview

There are two main non-interactive workflows:

1. Headless optimization batch runs.
2. A2 surrogate training and validation export.

## Headless Optimization

Entrypoint: `run/optimization/run_headless_optimization.py`

Purpose:

- run optimization without UI renderer
- optimize one or more XML assets
- save per-XML results and optional progress snapshots

### CLI options

- `--config`: required JSON configuration (typically exported from UI optimization tab)
- `--xml`: repeatable XML relative path under `data/assets`
- `--all-xml`: optimize all supported XMLs discovered by the runner
- `--result-prefix`: optional prefix applied to result names
- `--progress-file`: optional JSON progress snapshot written during run

### Examples

```bash
# Single XML
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --xml pincer/two_finger/scene.xml

# Multiple explicit XMLs
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --xml pincer/two_finger/scene.xml \
  --xml pincer/two_finger/other_scene.xml \
  --result-prefix nightly

# All supported XMLs with live progress file
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --all-xml \
  --progress-file data/plots/optimization/progress.json
```

### Runtime behavior

- one physics worker is reused across XML runs
- each XML triggers scenario + environment reset
- optimization history and best fitness are updated in shared state
- progress file writes are best-effort and atomic via temporary file replace

## Runtime Profiling for Speed-Scale Tuning

Canonical entrypoint: `run/architecture/profile_unified.py --suite scaling`

Purpose:

- quantify where runtime time is spent per loop stage
- estimate practical speed-scale efficiency limits
- support refactors of step execution and data movement

### Example

```bash
python run/architecture/profile_unified.py \
  --suite scaling \
  --controller MPC \
  --controller-rate-hz 50 \
  --fidelity-profile faithful \
  --scales 1,2,4,8,12,15 \
  --warmup 0.8 \
  --duration 2.2 \
  --poll-s 0.05
```

Recommended for refactor comparisons:

- pin `--controller` and `--controller-rate-hz` so pre/post runs stay apples-to-apples
- keep the same XML and speed-scale list across artifacts

Default output directory:

- `data/plots/performance_profile/run_<timestamp>/`

The machine-readable payload is written to `unified_profile_results.json`.
Within that payload, `speed_scaling[]` contains per-scale:

- loop rate and loop latency
- simulated-seconds per wall-second
- wall-seconds per simulated-second
- compute utilization and sleep-share percentages
- stage-level time shares (`controller_advance`, `env_step`, `observe`, etc.)
- controller cadence metadata (`controller_update_stride`, `controller_effective_rate_hz`, `controller_last_dt_s`)
- MuJoCo stepping metadata (`mujoco_sim_dt_s`, `mujoco_control_steps_per_batch`, `mujoco_batch_dt_s`)
- estimated MuJoCo throughput (`mujoco_batches_per_wall_second_est`, `mujoco_substeps_per_wall_second_est`)
- runtime bottleneck summary (`runtime_perf_top_stage`, `runtime_perf_top_stage_share_pct`)
- queue/drop diagnostics for telemetry transport

Related `cpu_diagnosis[]` rows capture CPU/wall/sim ratios for the same scale list,
plus an extra `headless_no_render` measurement at `--cpu-headless-scale`.

### Runtime Metric Glossary

Core throughput:

- `runtime_requested_sim_seconds_per_wall_second`:
  requested speed-scale target (xN => N sim_s/s wall).
- `runtime_effective_sim_seconds_per_wall_second`:
  measured throughput from runtime timing windows.
- `runtime_effective_wall_seconds_per_sim_second`:
  inverse throughput (lower is better).

Efficiency:

- `runtime_speed_efficiency_ratio`:
  `effective / requested`.
- `runtime_speed_efficiency_pct`:
  `100 * runtime_speed_efficiency_ratio`.

Controller cadence:

- `controller_sampling_rate_hz`:
  configured controller update target.
- `controller_update_stride`:
  optimization-time decimation stride (`1` means every cadence slot).
- `controller_effective_rate_hz`:
  effective controller cadence after stride.
- `controller_last_dt_s`:
  last applied controller delta time.
- `controller_update_lag_ratio`:
  `controller_last_dt_s / controller_effective_period_s`.
  value near `1.00` is healthy.

MuJoCo stepping:

- `mujoco_sim_dt_s`:
  MuJoCo model step dt.
- `mujoco_control_steps_per_batch`:
  number of substeps in one runtime batch.
- `mujoco_batch_dt_s`:
  simulated time advanced per batch.
- `mujoco_batches_per_wall_second_est`:
  estimated batch throughput.
- `mujoco_substeps_per_wall_second_est`:
  estimated raw substep throughput.

Runtime health:

- `runtime_perf_loop_rate_hz`, `runtime_perf_avg_loop_ms`:
  loop frequency and latency.
- `runtime_perf_compute_utilization_pct`:
  non-idle share against wall time.
- `runtime_perf_sleep_share_pct`:
  idle share (base sleep + optimization pacing sleep).
- `runtime_perf_top_stage`, `runtime_perf_top_stage_share_pct`:
  current dominant stage and its loop-share percentage.

### Interpreting Values

- Efficiency around 100% means speed target is matched.
- Efficiency below 100% means the runtime is compute-bound at that scale.
- Efficiency above 100% usually means speed overshoot or stale throughput sampling.
- Controller lag ratio near 1.00 means controller cadence tracks schedule.
- Controller lag ratio above 1.15 indicates timing quantization or compute delay.

### Runtime Fixes Applied (2026-04-03)

The following runtime corrections were introduced to stabilize efficiency and lag behavior:

1. MuJoCo batch quantization now follows controller period (`control_steps` derived from controller sampling period and model dt), reducing systematic low-scale lag drift.
2. Optimization speed pacing was added so runtime throughput tracks requested speed scale instead of free-running above target at low scales.
3. Throughput metrics now prefer stage-window runtime telemetry for `effective sim_s/s`, with EMA only as fallback before first perf window.
4. Runtime idle accounting now includes optimization pacing waits to keep compute-utilization percentages meaningful.

Expected impact:

- low-scale efficiency should stay near 100% (not persistently 150-180%) unless transient overshoot occurs right after reset.
- controller lag ratio should stay close to 1.00 across low and high scales.

Recommended comparison flow for refactors:

1. write a baseline artifact, for example `runtime_pipeline_profile_pre_refactor_YYYY_MM_DD.json`
2. apply runtime changes
3. write a post artifact, for example `runtime_pipeline_profile_post_refactor_YYYY_MM_DD.json`
4. compare throughput (`avg_sim_seconds_per_wall_second`) and stage costs (`stage_avg_ms`)

## Parallel Optimization Cost Profiling

Entrypoint: `run/architecture/profile_parallel_optimization.py`

Purpose:

- quantify computation cost scaling across parallel worker counts
- separate orchestration overhead from per-candidate evaluation cost
- validate parallel-run correctness (`worker_error_ratio == 0`)

Example:

```bash
python run/architecture/profile_parallel_optimization.py \
  --xml pincer/two_finger/pincer_hanging.xml \
  --workers 1,2,4,8 \
  --population-size 8 \
  --generations 1 \
  --repeats 1 \
  --speed-scale 12 \
  --fidelity-profile balanced \
  --sensor-families N1 \
  --scenarios manual_hold \
  --controller-types MPC
```

Default output:

- `data/plots/model_validation_reports/parallel_optimization_profile_2026_04_04.json`

### Parallel Optimization Metric Glossary

- `runtime_metrics.run_wall_s`:
  total optimization-worker wall time for the run.
- `runtime_metrics.parallel_batch_count`:
  number of parallel batches executed (`ceil(population_size / workers)` per generation).
- `runtime_metrics.parallel_submit_overhead_pct_of_run`:
  coordinator submit overhead share.
- `runtime_metrics.parallel_future_wait_share_pct_of_run`:
  share spent waiting for worker results (high value means workers are the bottleneck, not orchestration).
- `runtime_metrics.parallel_preview_overhead_pct_of_run`:
  share spent on preview-only candidate evaluation (runs once per generation, first batch only).
- `runtime_metrics.candidate_eval_wall_s_mean`:
  mean wall time per candidate evaluation inside worker runtimes.
- `runtime_metrics.candidate_wall_per_sim_s_mean`:
  mean wall-seconds per simulated-second for candidate evaluation.
- `runtime_metrics.candidate_controller_compute_ms_mean`:
  mean controller-compute stage estimate sampled during candidate evaluation.
- `runtime_metrics.worker_error_ratio`:
  fraction of candidates that failed in workers; must remain zero for valid optimization outcomes.

### Parallel Worker Count Policy

Any worker count in `[1, population_size]` is valid. The previous factor-only restriction
(only exact divisors of population size) was removed on 2026-04-05. Partial final batches
are handled correctly via ceiling division.

### Reproducibility

Set `optimization_seed` to a nonzero integer for deterministic optimization (same populations,
mutations, and elite selections). Default `optimization_seed=0` uses system entropy (non-deterministic).
When seed is set, the value is recorded in the result payload under `run_config.seed`.

### Empirical Bottleneck Snapshot (2026-04-04)

Artifact:

- `data/plots/model_validation_reports/parallel_optimization_profile_2026_04_04.json`

Observed for `MPC`, `N1`, `manual_hold`, speed-scale `x12`, population `8`, generation `1`:

- speedup from 1 to 8 workers: about `7.44x` (parallel efficiency about `0.93`)
- orchestration submit overhead remained low (roughly `0.03%` to `0.55%`)
- coordinator wait share stayed high (about `99%`), indicating candidate evaluation is the dominant cost
- worker error ratio stayed at `0.0` after worker-runtime wiring fixes

## Runtime UI Coupling Profiling

Canonical entrypoint: `run/architecture/profile_unified.py --suite ui`

Purpose:

- isolate render and UI dataflow impact on optimization throughput
- compare no-render, render-only, queue-drain, and queue materialization variants

Example:

```bash
python run/architecture/profile_unified.py \
  --suite ui \
  --controller MPC \
  --controller-rate-hz 50 \
  --fidelity-profile faithful \
  --scale 15 \
  --duration 4 \
  --warmup 1.2 \
  --poll-s 0.05
```

Results are written to `unified_profile_results.json` under `ui_coupling[]`.

Key outputs per variant:

- `avg_sim_seconds_per_wall_second`
- queue backlog and drop count
- UI workload cost (`ui_avg_work_ms`, `ui_max_work_ms`)
- stage-share map from runtime perf windows

For interpretation and recommendations, see:

- `docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-review-2026-04-03.md`
- `docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-deep-dive-2026-04-03.md`

## MPC Rate/Horizon/Speed Interaction Profiling (Phase 2)

Entrypoint: `run/architecture/profile_mpc_rate_horizon_speed.py`

Purpose:

- sweep MPC sampling frequency, horizon length, and speed scale together
- quantify where speed-up begins to collapse for heavier MPC settings
- produce machine-readable interaction summaries for tuning decisions

Example:

```bash
python run/architecture/profile_mpc_rate_horizon_speed.py \
  --controller-rates-hz 25,50,75,100 \
  --mpc-horizons 6,12,24,40 \
  --scales 4,8,12,15,20 \
  --fidelity-profile faithful \
  --headless-no-render \
  --warmup-wall-s 0.8 \
  --sample-wall-s 2.2 \
  --poll-s 0.05
```

Output:

- one JSON artifact in `data/plots/model_validation_reports/`
- includes raw per-combination metrics and summarized interaction statistics

Important output fields:

- `results[]`: one entry per `(rate_hz, horizon, speed_scale)`
- `interaction_summary.by_speed_scale`: per-scale aggregate and best tuple
- `interaction_summary.by_speed_scale.<scale>.best_controller_rate_hz`
- `interaction_summary.by_speed_scale.<scale>.best_mpc_horizon`
- `interaction_summary.by_speed_scale.<scale>.best_sim_seconds_per_wall_second`
- `interaction_summary.by_speed_scale.<scale>.corr_horizon_rate_vs_controller_advance_ms`
- `interaction_summary.global_corr_horizon_rate_vs_controller_advance_ms`

Tuning guidance from phase-2 findings:

- if targeting high speed scales (`>= 12`), start with lower rates and shorter horizons
- increase horizon first only if control quality requires it, then re-check throughput loss
- avoid simultaneous high rate + high horizon at high scales unless throughput loss is acceptable

Related phase-2 render update:

- optimization render cadence can be decoupled from physics cadence via
  `optimization_render_decouple` and `optimization_render_max_fps`
- this reduces UI/render coupling cost during optimization, but does not remove
  controller compute limits captured by the interaction sweep

### What is optimized

Current optimization surfaces can include:

- material/morphology parameters (young, damping, poisson)
- sensor-family and tip profile settings
- controller parameters (PID or MPC gene subsets)
- objective weights and warmup logic

Exact active genes depend on the exported config.

### Controller Input Filter Genes in Evolution

When `controller_input_filter_method` and filter coefficients are part of the
gene set, candidate stability is sensitive to measurement-filter behavior.

Available methods:

- `lpf`
- `abg`
- `robust_lpf`

Practical guidance for `cmaes_cov` runs:

1. keep `controller_input_filter_method` evolvable across at least `abg,robust_lpf`
2. keep alpha/beta/gamma ranges bounded to [0, 1] (default search bounds)
3. prefer `robust_lpf` when heavy sensor noise/outliers are present or when early CMA generations show controller-input spikes

`robust_lpf` is intended for broad-search robustness:

- alpha: smoothing weight
- beta: innovation saturation strength
- gamma: per-step slew cap

This reduces reward hacking via transient filter explosions and improves fitness
signal quality under mixed/noisy scenario batches.

## A2 Surrogate Training and Validation

Entrypoint: `run/model_validation/train_a2_surrogate.py`

Purpose:

- train A2 forward surrogate from localization data
- export runtime artifact consumed by `SurrogateSensor`
- export machine-readable validation report

### Default paths

- input localization dataset: `data/surrogate/data/A2.mat`
- output artifact: `data/sensor_models/surrogate/A2_surrogate.npz`
- output report: `data/plots/model_validation_reports/a2_surrogate_model_validation_report.json`

### Example

```bash
python run/model_validation/train_a2_surrogate.py \
  --localize-mat data/surrogate/data/A2.mat \
  --artifact-out data/sensor_models/surrogate/A2_surrogate.npz \
  --report-out data/plots/model_validation_reports/a2_surrogate_model_validation_report.json
```

### Artifact contract highlights

The exported NPZ is expected to include:

- selected output channel indices
- layer weights and biases
- output dimension metadata
- input scaling assumptions used in training

Keep training and runtime scales synchronized through sensing defaults.

## Validation Recommendations

After workflow changes, run:

```bash
# Full baseline
bash src/scripts/check_sanity.sh

# Optimization-specific regressions
python -m pytest \
  src/tests/test_optimization_family_selector.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_scenario_sampling.py -q

# Sensor/model integration regressions
python -m pytest \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_physics_models.py -q
```

## Reproducibility Checklist

1. Record config JSON and seed-related fields.
2. Record XML list and scenario selection.
3. Persist result names and progress snapshots.
4. Store validation reports and key plots with timestamps.
5. Keep docs updated when config schema changes.

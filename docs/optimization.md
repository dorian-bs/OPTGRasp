# Optimization and Validation

Production optimization and model-validation workflows.

## Headless Optimization

**Entrypoint:** `run/optimization/run_headless_optimization.py`

Runs evolutionary optimization without the UI renderer. Optimizes controller parameters across one or more XML assets.

### CLI

```bash
# Single XML
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --xml pincer/two_finger/scene.xml

# Multiple XMLs
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --xml pincer/two_finger/scene.xml \
  --xml pincer/two_finger/other_scene.xml \
  --result-prefix nightly

# All supported XMLs
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --all-xml
```

**Options:** `--config` (required JSON), `--xml` (repeatable path under `data/assets`), `--all-xml`, `--result-prefix`, `--progress-file` (JSON snapshot during run).

### Architecture

The headless runner reuses `SharedState` + `PhysicsThread` without a renderer. It mounts the optimization flow, iterates generations, and saves per-XML results.

Key modules:
- `optimization/headless_runner.py` - orchestration
- `optimization/core/evolution.py` - CMA-ES encoding/decoding, population tracking
- `optimization/variables/registry.py` - controller gene registry with search bounds
- `optimization/fitness_accumulator.py` - fitness scoring with event-driven barrier

### Reproducibility

- Fixed random seed for candidate sampling.
- Deterministic scenario ordering.
- Schema-versioned result payloads.
- Same `SharedState` and control lifecycle as interactive mode.

## A2 Surrogate Training

**Entrypoint:** `run/model_validation/train_a2_surrogate.py`

Trains MLP surrogate from localization data and exports NPZ artifact for runtime use.

**Output:** surrogate artifact in `data/sensor_models/`, validation plots in `data/plots/validation/`.

## Profiling Tools

### Unified Profiler

```bash
python run/architecture/profile_unified.py --suite scaling
python run/architecture/profile_unified.py --suite full
```

Generates reproducible profiling snapshots across optimization speed scales. Output: stage timing, flamegraph, cProfile data.

### Max Timescale Profiler

```bash
python run/architecture/profile_max_timescale.py
```

Two-phase profiling: finds maximal stable time scale, then profiles optimal batch size.

### MPC Rate/Horizon Profiler

```bash
python run/architecture/profile_mpc_rate_horizon_speed.py
```

Sweeps MPC solver throughput across rate/horizon/speed-scale combinations. Use to find the speed-scale ceiling for a given MPC configuration.

### Parallel Optimization Profiler

```bash
python run/architecture/profile_parallel_optimization.py
```

Process-parallel scaling audit: measures throughput gains from parallel evaluation workers.

### Architecture Analyzer

```bash
python run/architecture/analyze_codebase_graph.py \
  --repo-root . \
  --roots src/robot_grasp run \
  --output-dir .artifacts/architecture
```

Generates import/call dependency graph and coupling hotspot report.

## Profiling Metrics Glossary

### Controller/Stepping Diagnostics

| Metric | Meaning |
|--------|---------|
| `controller_update_stride` | MuJoCo steps between controller updates |
| `controller_effective_rate_hz` | Actual controller frequency |
| `controller_last_dt_s` | Wall time of last controller update |
| `mujoco_sim_dt_s` | MuJoCo timestep |
| `mujoco_control_steps_per_batch` | Steps per physics batch |
| `mujoco_batch_dt_s` | Sim time per batch |
| `mujoco_batches_per_wall_second_est` | Throughput estimate |

### Runtime Performance

| Metric | Meaning |
|--------|---------|
| `runtime_perf_compute_utilization_pct` | Fraction of loop spent computing |
| `runtime_perf_sleep_share_pct` | Fraction of loop sleeping |
| `runtime_perf_top_stage` | Hottest compute stage |
| `runtime_perf_top_stage_share_pct` | Hottest stage fraction |

## Quality Gates

```bash
python -m pytest \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scenario_sampling.py \
  src/tests/test_optimization_evolution_plot_data.py -q
```

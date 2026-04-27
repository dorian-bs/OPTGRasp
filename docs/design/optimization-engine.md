---
type: doc
status: active
updated: 2026-04-28
tags: [optimization, cma-es, headless, fitness, profiling]
---

> **Nav:** [Home](../index.md) / [Design](.)
>
> [Runtime](runtime-architecture.md) | [Module Map](module-map.md) | [Control](control-system.md) | [Sensors](sensor-modeling.md) | [UI](ui-subsystem.md) | **Optimization**

# Optimization Engine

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

Headless optimization always runs with strict sensor-model checks enabled. Missing calibration artifacts or unknown sensor families must fail fast rather than falling back to an ideal or deterministic surrogate path.

### Architecture

The headless runner reuses `SharedState` + `PhysicsThread` without a renderer. It mounts the optimization flow, iterates generations, and saves per-XML results. Dependencies are injected — the runner does not import from `ui/`.

Key modules:
- `optimization/headless_runner.py` — orchestration (dependency-injected, no UI imports)
- `optimization/core/evolution.py` — CMA-ES encoding/decoding, population tracking
- `optimization/core/engine.py` — candidate generation, mutation, population stepping, convergence
- `optimization/core/fitness.py` — fitness weight resolution and score computation
- `optimization/core/defaults.py` — optimization-local constants (independent of UI defaults)
- `optimization/core/cross_validation.py` — scenario train/validation split and generalization tracking
- `optimization/variables/registry.py` — controller gene registry with search bounds
- `optimization/fitness_accumulator.py` — fitness scoring with event-driven barrier

### Fitness Components

Fitness is computed by `compute_fitness_score()` in `optimization/core/fitness.py`. Weights are resolved from config via `resolve_fitness_weights()`.

| Component | Weight Key | Description |
|-----------|-----------|-------------|
| Force tracking | `tracking` | Primary objective — mean distance from target force |
| Overshoot safety | `overshoot` | Penalizes measured force above target |
| Smoothness | `smoothness` | Combines error variance and step-to-step jitter |
| Runtime effort | `effort` | Penalizes actuator command magnitude |
| Manufacturing cost | `cost` | Penalizes estimated sensor-family and noise-quality preset cost |

### Gene Encoding

Each candidate is a flat numpy vector mapping to controller parameters via the variable registry (`optimization/variables/registry.py`). Bounds are per-gene with log-scale support for parameters spanning orders of magnitude (MPC weights).

### Config Schema

Optimization config JSON must include:
- `generations` (int): Total generation budget
- `population_size` (int): Candidates per generation
- `scenarios` (list[str]): Scenario IDs for evaluation
- `fitness_weights` (dict): Component weight overrides
- `controller_type` (str): `"pid"` or `"mpc"`

Schema validation is enforced by `PersistenceService` using structural validators in `ui/runtime/shared/schemas.py`.

### Reproducibility

- Fixed random seed for candidate sampling.
- Deterministic scenario ordering.
- Schema-versioned result payloads.
- Same `SharedState` and control lifecycle as interactive mode.
- Strict sensor-model validation in headless runs; realism fallbacks are UI-only experimentation tools, not optimization defaults.

### Convergence Detection and Early Stopping

The CMA-ES loop supports convergence-based early termination via `ConvergenceDetector` (in `optimization/core/engine.py`). Early stopping fires when **all** of the following hold simultaneously:

1. **Fitness stagnation**: `abs(best_fitness[gen] - best_fitness[gen - patience]) < fitness_tolerance` for `patience` consecutive generations.
2. **Covariance health**: The covariance condition number `kappa = max(eigenvalues) / min(eigenvalues)` is below `max_condition_number` (i.e. the search distribution is not degenerate).
3. **Minimum generation floor**: At least `min_generations` have elapsed.

**Defaults (conservative, easily disabled):**

| Parameter | Default | Description |
|-----------|---------|-------------|
| `fitness_tolerance` | `1e-4` | Minimum absolute fitness delta to count as progress |
| `patience` | `5` | Consecutive stagnant generations required |
| `max_condition_number` | `1e6` | Covariance condition number ceiling |
| `min_generations` | `10` | Minimum generations before eligibility |

The detector emits a structured `log_event` (`cmaes_early_stop`) when early stopping triggers, including generation count, stagnant streak, and fitness delta.

To disable early stopping, set `patience` higher than `generations` or `min_generations` above the total generation budget.

**Covariance condition number** is computed by `covariance_condition_number()` in `optimization/core/evolution.py`. A high condition number indicates an ill-conditioned search ellipsoid where one dimension dominates — early stopping is blocked in this state to avoid premature convergence on a degenerate distribution.

### Scenario Cross-Validation

`ScenarioCrossValidator` (in `optimization/core/cross_validation.py`) splits the scenario pool into disjoint train/validation sets and tracks generalization fitness across generations. This detects overfitting to specific scenarios during optimization.

**Workflow:**

1. Before the CMA-ES loop, call `split_scenarios(scenario_ids)` to partition the pool (default 80/20 train/val split).
2. Each generation, the population is evaluated on train scenarios only.
3. After each generation, the best candidate is evaluated on validation scenarios via the event-driven evaluation path.
4. The generalization gap is computed: `gap = abs(train_fitness - val_fitness) / max(abs(train_fitness), epsilon)`.
5. A warning is emitted when `gap > 0.2` (configurable), flagging potential overfitting.

**Defaults:**

| Parameter | Default | Description |
|-----------|---------|-------------|
| `val_ratio` | `0.2` | Fraction of scenarios reserved for validation |
| `gap_warning_threshold` | `0.2` | Generalization gap above which a warning is emitted |

**Edge cases:**

- When only 1 scenario is available, validation is skipped entirely (no split possible).
- Validation always uses the event-driven evaluation path (no polling path fragility).
- Train and validation sets are always disjoint; duplicates in the input pool are removed.

The `summary()` method returns a dict with `validation_fitness_history`, `generalization_gap_history`, `final_validation_fitness`, `final_generalization_gap`, and `mean_generalization_gap` for inclusion in optimization result payloads.

## A2 Surrogate Training

**Entrypoint:** `run/model_validation/train_a2_surrogate.py`

Trains MLP surrogate from localization data and exports NPZ artifact for runtime use.

**Output:** surrogate artifact in `data/sensor_models/`, validation plots in `data/plots/validation/`.

## Profiling Tools

### Unified Profiler

```bash
python run/architecture/profilers/profile_unified.py --suite scaling
python run/architecture/profilers/profile_unified.py --suite full
```

Generates reproducible profiling snapshots across optimization speed scales. Output: stage timing, flamegraph, cProfile data.

### Max Timescale Profiler

```bash
python run/architecture/profilers/profile_max_timescale.py
```

Two-phase profiling: finds maximal stable time scale, then profiles optimal batch size.

### MPC Rate/Horizon Profiler

```bash
python run/architecture/profilers/profile_mpc_rate_horizon_speed.py
```

Sweeps MPC solver throughput across rate/horizon/speed-scale combinations.

### Parallel Optimization Profiler

```bash
python run/architecture/profilers/profile_parallel_optimization.py
```

Process-parallel scaling audit: measures throughput gains from parallel evaluation workers.

### Architecture Analyzer

```bash
python run/architecture/codebase_analysis/analyze_codebase_graph.py \
  --repo-root . \
  --roots src/robot_grasp run \
  --output-dir .artifacts/architecture
```

Generates import/call dependency graph and coupling hotspot report.

> See [Test Commands](../testing/test-commands.md) for optimization-domain validation commands.
> See [Parameter Ranges](../reference/parameter-ranges.md) for profiling metrics glossary and config parameters.
> See [Control System](control-system.md) for controller parameters being optimized.

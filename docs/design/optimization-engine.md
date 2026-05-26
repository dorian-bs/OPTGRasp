---
type: doc
status: active
updated: 2026-05-26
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
The runner consumes JSON exported from the dashboard optimization tab and maps
its `optimization_*` fields onto a headless session before starting the batch.

### CLI

```bash
# Single XML
python run/optimization/run_headless_optimization.py \
  --config data/control_profiles/optimization_fixed_defaults.json \
  --xml pincer/two_finger/scene.xml

# Multiple XMLs
python run/optimization/run_headless_optimization.py \
  --config data/control_profiles/optimization_fixed_defaults.json \
  --xml pincer/two_finger/scene.xml \
  --xml pincer/two_finger/other_scene.xml \
  --result-prefix nightly

# All supported XMLs
python run/optimization/run_headless_optimization.py \
  --config data/control_profiles/optimization_fixed_defaults.json \
  --all-xml
```

**Options:** `--config` (required JSON), `--xml` (repeatable path under `data/assets`), `--all-xml`, `--result-prefix`, `--progress-file` (JSON snapshot during run).

Headless optimization always runs with strict sensor-model checks enabled. Missing calibration artifacts or unknown sensor families must fail fast rather than falling back to an ideal or deterministic surrogate path.

### Architecture

The headless runner reuses `SharedState` + `PhysicsThread` without a renderer. It mounts the optimization flow, iterates generations, and saves per-XML results. Dependencies are injected — the runner does not import from `ui/`.

```text
Interactive mode:
  UIManager <-> SharedState <-> PhysicsThread

Headless mode:
  Headless runner <-> SharedState <-> PhysicsThread
```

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
| Manufacturing cost | `cost` | Penalizes estimated sensor-family and noise-quality preset cost. See [Manufacturing Cost Model](../reference/manufacturing-cost-model.md). |

### Gene Encoding

Each candidate carries a fixed-family token plus a flat numpy vector of continuous controller and material parameters. The vector is encoded via `candidate_to_vector()` / `vector_to_candidate()` in `optimization/core/evolution.py`. Bounds are per-gene with log-scale support for parameters spanning orders of magnitude (MPC weights).

### Sensor-Family Evolution Modes

The optimization tab exposes a sensor-family evolution mode in
Optimization -> Parameters -> Sensor.

**Split population** is the default. Each active sensor family (ideal, P1, N1,
A2, R1, D1, H1) evolves its own independent CMA-ES distribution — its own mean
vector and covariance matrix. A candidate's `family` field is the **partition
key**: it is fixed at creation time and is never mutated. Fitness from family A
updates only family A's Gaussian; family B's distribution is never touched.

**Genome gene** keeps one shared population and evolves `family` as a discrete
categorical gene alongside sensor groups, controller types, material presets,
and noise presets. The selected family list is still the allowed set; candidates
cannot move outside it. Continuous material bounds use the union of selected
family-specific ranges when per-family material ranges are enabled, then each
candidate is clipped back to the resolved family before evaluation.

### Per-Family Independent Genomes

This section applies when the sensor-family mode is **Split population**.

**Population split:** the total population is divided evenly across active families (remainder seats distributed round-robin). With `pop_size=32` and 3 families: 11 / 11 / 10.

**Per-family evolution spec:** `build_per_family_specs()` in `optimization/core/evolution.py` returns one spec per active family. The `family` key does not appear in `categorical_values` in split mode — sensor groups, controller types, and noise presets remain evolvable within each family's spec.

**Data path:** `cmaes_next_generation_multi_family()` in `optimization/core/engine.py` fans the per-family breeder across active families, derives a deterministic per-family sub-RNG from `(session_seed, family)`, and concatenates the per-family offspring into a single next-generation population. `split_population_across_families()` computes the even population split.

**State:** `cma_states: dict[family, {"mean": ndarray, "cov": ndarray}]` is held in memory in the optimization session. It is not persisted across UI restarts.

**UI feedback:** the optimization panel shows a "Per-Family Progress" panel with one row per active family reporting best fitness, best-solution manufacturing cost (USD), generation count, evaluated count, and σ-proxy (`mean(diag(cov))`). The fitness plot shows one curve per active family alongside the global best and mean curves.

### Exported Config Surface

The headless runner no longer consumes a tiny standalone schema. It expects the
same exported optimization-tab fields used by the UI and fills missing values
from `optimization_preferences_defaults()`.

| Field Group | Representative Keys | Purpose |
|---|---|---|
| Search-space selection | `optimization_sensor_groups_text`, `optimization_sensor_families_text`, `optimization_sensor_family_evolution_mode`, `optimization_scenarios_text` | Selects robot tips, sensor families, whether families split the population or evolve as a genome gene, and scenario set |
| Controller search surface | `optimization_controller_genes_text`, `optimization_controller_types_text`, `optimization_input_filter_methods_text` | Chooses which controller parameters and filter methods can evolve |
| Evolution budget | `optimization_pop_size`, `optimization_generations`, `optimization_parallel_workers`, `optimization_algorithm`, `optimization_seed`, `optimization_cma_*` | Sets population size, generation count, worker count, algorithm, and CMA-ES tuning |
| Runtime and realism | `optimization_eval_duration_s`, `optimization_runtime_speed_scale`, `optimization_sensor_model_strict_mode`, `optimization_use_noisy_measurement` | Controls evaluation duration, simulation speed, strict sensor validation, and noisy measurement use |
| Objective weights | `optimization_fitness_tracking_weight`, `optimization_fitness_overshoot_weight`, `optimization_fitness_smoothness_weight`, `optimization_fitness_effort_weight`, `optimization_fitness_cost_weight`, `optimization_fitness_grid_enabled`, `optimization_fitness_*_min`, `optimization_fitness_*_max`, `optimization_fitness_*_samples`, `optimization_fitness_warmup_skip_s` | Sets the scoring trade-offs; optional grid mode runs each sampled objective-weight combination sequentially |
| Material and hardware coevolution | `optimization_coevolve_material`, `optimization_material_*`, `optimization_material_range_scope`, `optimization_material_family_ranges_json`, `optimization_material_preset_scope`, `optimization_material_family_presets_json`, `optimization_noise_quality_preset`, `optimization_noise_quality_presets_text`, `optimization_coevolve_noise_quality_preset` | Expands the search beyond controller gains into materials and sensing cost/noise choices |
| Output naming | `optimization_result_name` | Names saved result payloads |

Important runtime rule: `optimization_sensor_model_strict_mode` must stay true
for headless runs. The runner rejects configs that allow silent sensor-model
fallbacks.

Headless runs launched from the dashboard use the same optimization preference
payload and the same result persistence naming path as non-headless runs. The
UI-supplied `optimization_result_name` is passed through unchanged; empty names
auto-generate `opt_0001`-style names, and duplicate names receive the same
numeric suffixes (`name_2.json`, `name_3.json`, ...). For multi-XML headless
batches, each XML starts from the exported UI runtime baseline so one XML's
applied best candidate does not become the next XML's starting point.
When fitness grid search is enabled, the UI-supplied result name is used as a
dedicated subfolder under `data/optimization_results/`; each sampled fitness
configuration saves its own result file whose name includes the objective
weights. Per-objective sample counts are integers. For a nonzero range,
samples are equally spaced across inclusive min/max endpoints; equal min/max
values collapse to one fixed value regardless of the sample count.
Progress snapshots include the same mean, global-best, and per-family best
fitness histories used by the dashboard optimization fitness plot, so headless
monitoring follows the same graph conventions as interactive runs.
They also include the total generation budget and completed generation wall-time
history so the dashboard can display a live ETA from recent generation averages.

When `optimization_material_range_scope` is `general`, continuous tip-material
search uses the shared `optimization_young_*`, `optimization_damping_*`, and
`optimization_poisson_*` ranges. When it is `specific`,
`optimization_material_family_ranges_json` supplies per-sensor-family tip ranges
for active families while object-material randomization continues to use the
shared ranges.

When `optimization_material_mode` is `preset_subset`,
`optimization_material_preset_scope` chooses whether all active families share
`optimization_material_presets_text` or each family reads its allowed preset set
from `optimization_material_family_presets_json`. Candidate manufacturing cost
includes the chosen tip material preset cost in addition to the sensor-family
and noise-quality costs.

### Reproducibility

- Fixed random seed for candidate sampling.
- Deterministic scenario ordering.
- Schema-versioned result payloads.
- Same `SharedState` and control lifecycle as interactive mode.
- Strict sensor-model validation in headless runs; realism fallbacks are UI-only experimentation tools, not optimization defaults.

### Execution Modes

Optimization runs on the CPU reference path only. When
`optimization_parallel_workers > 1`, orchestration fans out evaluations across
hidden worker processes; otherwise it evaluates candidates in the single shared
runtime.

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

### Outputs

Each XML run emits a result payload and may also write a progress snapshot when
`--progress-file` is supplied. Progress snapshots include the current XML,
generation index, best fitness, generation histories, and completion status so
long runs can be monitored without opening the UI.

Saved result payloads are analysis-ready JSON files. In addition to the top
candidate genomes and fitness histories, they include objective weights,
per-candidate raw quality factors, weighted fitness penalty contributions,
scenario definitions and summaries, grasped-object context, selected search
space/parameter-landscape bounds, per-family progress, and a flat
`comparison_row` designed for CSV or Excel aggregation. Optimizer-internal
CMA-ES tuning parameters are intentionally omitted from this analysis metadata;
compare runs using the human-selected fitness weights, scenarios, object/setup
context, and searched parameter landscape instead.

Each saved optimization result also writes a concise companion JSON file with
the same filename under `data/paper_results/`. The companion keeps the source
result filename, run budget, optimization algorithm, fitness weights, selected
optimization-tab search parameters, best overall solution, and best solution per
sensor family with objective-level quality factors and weighted penalties. Use
this file for paper-scale aggregation when the full result payload is too large.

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
> See [Parameter Ranges](../reference/parameter-ranges.md) for profiling metrics, defaults, and optimization field ranges.
> See [Manufacturing Cost Model](../reference/manufacturing-cost-model.md) for the cost-term inputs.
> See [Control System](control-system.md) for controller parameters being optimized.

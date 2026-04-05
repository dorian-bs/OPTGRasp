---
type: reference
status: active
updated: 2026-04-05
tags: [llm, workflow, meta-optimization, hyperparameter-tuning, context]
---

# Shared Context For Meta-Optimization Auto-Tuning Batches

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. .github/instructions/python-documentation-convention.instructions.md
4. docs/reference/60_code-map/module-intent-registry.json
5. docs/reference/60_code-map/app-development-code-map.md
6. docs/simulator-usage/optimization-and-validation.md
7. docs/simulator-usage/simulator-architecture.md

## Mandatory Repo Memory Reads

Read these memory files before editing:

- /memories/repo/optimization_throughput_audit_2026_04_05.md
- /memories/repo/parallel_optimization_audit_2026_04_05.md
- /memories/repo/optimization_cma_mixed_scale_normalization_2026_03_22.md

## Product Mission Context

OPT is a realism-first robotics simulator for sim-to-real transfer of tactile
grasp control. The optimization system evolves controller parameters, material
properties, and sensor configurations to find optimal grasp policies.

The meta-optimization system exists to **eliminate manual hyperparameter tuning**
of the evolution strategy itself. Each robot configuration (XML, gripper geometry,
sensor suite) may require different optimizer settings for efficient convergence.
The meta-optimizer discovers these settings automatically.

### Why Not Just Use Canonical CMA-ES Parameters?

The OPT CMA-ES implementation is a **simplified variant** — it uses EMA-based
mean/covariance updates without evolution paths or cumulative step-size adaptation
(CSA). This means the standard Hansen parameter formulas (which rely on evolution
path mechanics) do not directly apply. The `step_scale`, `mean_lr`, `cov_lr`,
and `elite_frac` parameters interact non-trivially with:

- The mixed continuous/categorical gene space (material properties + controller type + filter method)
- The noisy fitness landscape (stochastic MuJoCo contact dynamics)
- The multi-scenario evaluation (fitness averaged across task trajectories)
- Population sizes that are small by CMA-ES standards (8-64 vs typical 4+3ln(n))

This makes Bayesian HP optimization the right tool: it efficiently navigates
a complex, noisy, problem-specific meta-landscape.

## Primary Source Files

### Optimization Core (Inner Loop — DO NOT MODIFY without explicit instruction)
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` — UIOptimizationMixin (~4800 lines)
  - `_cmaes_next_population()` — CMA-ES generation step
  - `_run_optimization_worker()` — main generation loop
  - `_evaluate_candidate()` — single candidate evaluation
  - `_optimization_preferences_payload()` — HP serialization
- `src/robot_grasp/optimization/core/evolution.py` — gene encoding, vector transforms
- `src/robot_grasp/optimization/fitness_accumulator.py` — fitness collection
- `src/robot_grasp/optimization/variables/registry.py` — gene registry
- `src/robot_grasp/optimization/headless_runner.py` — headless CLI harness

### Configuration
- `src/robot_grasp/ui/runtime/shared/defaults.py` — all default constants
- `src/robot_grasp/config/scenarios/` — scenario definitions
- `src/robot_grasp/config/xml/builder.py` — XML construction

### New Module Location
- `src/robot_grasp/optimization/meta/` — **all new meta-optimization code goes here**
- `run/optimization/run_meta_optimization.py` — **new CLI entrypoint**

## Meta-Optimization Hyperparameter Space

The outer loop optimizes these inner-loop hyperparameters:

### Tier 1: High-Impact (always included)
| Parameter | Type | Range | Default | Why Tune |
|-----------|------|-------|---------|----------|
| `optimization_pop_size` | int | [4, 48] | 8 | Exploration vs compute budget |
| `optimization_cma_step_scale` | float | [0.05, 2.0] | 0.35 | Sampling spread — too high = chaotic, too low = premature convergence |
| `optimization_cma_mean_lr` | float | [0.1, 1.0] | 0.60 | Mean update speed — too high = oscillation, too low = slow tracking |
| `optimization_cma_cov_lr` | float | [0.05, 0.8] | 0.30 | Covariance adaptation speed |
| `optimization_cma_elite_frac` | float | [0.1, 0.7] | 0.35 | Selection pressure |
| `optimization_elite_count` | int | [1, pop_size/2] | 2 | Elitism strength |

### Tier 2: Medium-Impact (included when budget allows)
| Parameter | Type | Range | Default | Why Tune |
|-----------|------|-------|---------|----------|
| `optimization_fitness_error_weight` | float | [0.5, 5.0] | 1.0 | Force error emphasis |
| `optimization_fitness_overshoot_weight` | float | [0.1, 3.0] | 0.60 | Overshoot penalty |
| `optimization_fitness_stability_weight` | float | [0.05, 2.0] | 0.20 | Variance penalty |
| `optimization_fitness_ideal_input_similarity_weight` | float | [0.1, 2.0] | 0.35 | Ideal tracking |
| `optimization_cma_category_mutation_prob` | float | [0.05, 0.5] | 0.20 | Discrete gene exploration |
| `optimization_eval_duration_s` | float | [1.0, 5.0] | 2.0 | Evaluation fidelity vs speed |

### Tier 3: Low-Impact (fixed unless explicitly requested)
| Parameter | Type | Range | Default | Why Fixed |
|-----------|------|-------|---------|-----------|
| `optimization_cma_cov_reg` | float | [1e-7, 1e-3] | 1e-5 | Numerical stability; rarely needs tuning |
| `optimization_fitness_command_effort_weight` | float | [0.0, 0.5] | 0.05 | Minor penalty |
| `optimization_fitness_noise_quality_weight` | float | [0.0, 1.0] | 0.15 | Noise robustness |
| `optimization_algorithm` | cat | {cmaes_cov, ga_elite} | cmaes_cov | CMA-ES almost always better |

## Meta-Objective Function Design

The meta-objective evaluates a set of inner-loop hyperparameters by:

1. Running the inner optimization N_SEEDS times (default 3) with different random seeds.
2. Collecting per-run metrics: best_fitness, convergence_generation, final_variance.
3. Computing a composite meta-score:

```
meta_score = (
    w_fitness * mean(best_fitness_across_seeds)
    + w_convergence * mean(convergence_speed_across_seeds)
    - w_variance * std(best_fitness_across_seeds)
)
```

Where:
- `best_fitness` = best candidate fitness at end of run (higher is better)
- `convergence_speed` = generation at which 90% of final fitness was reached (lower → higher score)
- `std(best_fitness)` = cross-seed variance penalty (lower is better)

This multi-objective formulation rewards HP configs that:
1. Find good solutions (high fitness)
2. Find them quickly (fast convergence)
3. Do so reliably (low variance across seeds)

## Inner-Loop Harness Contract

The meta-optimizer calls the inner loop through a clean API:

```python
def run_inner_optimization(
    xml_path: str,
    hparams: dict,
    seed: int,
    generations: int = 40,
    progress_callback: Callable | None = None,
) -> InnerOptimizationResult:
    """Run one inner-loop optimization and return structured result.

    Returns InnerOptimizationResult with:
        best_fitness: float
        best_candidate: dict
        fitness_history: list[float]  # per-generation best
        mean_history: list[float]     # per-generation mean
        wall_time_s: float
        generations_run: int
    """
```

This wraps `HeadlessOptimizationSession` without modifying its internals.

## Early Stopping / Pruning

Use Hyperband-style pruning in the outer loop:

1. Run inner optimization for a **reduced** number of generations (e.g., 10/40).
2. Report intermediate meta-fitness to Optuna.
3. Optuna prunes unpromising HP configurations before full evaluation.
4. Surviving configurations run the full generation budget.

This can reduce total meta-optimization wall time by 2-4x.

## Determinism Contract

- Meta-optimization must be reproducible under fixed `meta_seed`.
- Inner-loop runs must use `meta_seed + trial_index + seed_offset` for deterministic seeding.
- SQLite storage enables resume after interruption without re-running completed trials.

## Global Guardrails

1. **Do not modify inner-loop optimization behavior**. The meta-optimizer is a
   pure wrapper. No changes to `_cmaes_next_population()`, `_evaluate_candidate()`,
   or fitness computation.
2. **Preserve headless runner contract**. The meta-optimizer calls the same code
   path as `run_headless_optimization.py`.
3. **Keep meta-optimization results deterministic** under fixed meta-seed.
4. **Use structured logging** via `robot_grasp.config.runtime_logging` for all
   meta-optimization events.
5. **Keep wall-time overhead < 5%** for meta-orchestration vs inner-loop compute.
6. **Output must be directly loadable** as optimization preferences in both
   headless and UI modes.

## Validation Command Sets

Inner-loop correctness (must pass before and after):
```bash
python -m pytest \
  src/tests/test_optimization_event_driven_eval.py \
  src/tests/test_optimization_evolution_moving_average.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_scenario_sampling.py -q
```

Controller safety (must pass unchanged):
```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```

Meta-optimization tests (new, added by this pack):
```bash
python -m pytest \
  src/tests/test_meta_optimization_harness.py \
  src/tests/test_meta_optimization_scoring.py \
  src/tests/test_meta_optimization_determinism.py -q
```

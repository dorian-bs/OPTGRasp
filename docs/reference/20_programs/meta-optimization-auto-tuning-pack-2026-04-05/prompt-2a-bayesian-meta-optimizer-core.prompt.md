---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, meta-optimization, bayesian, optuna, tpe, hyperband]
decision: 2A
---

# Prompt 2A — Bayesian Meta-Optimizer Core

## Prompt Text

You are executing meta-optimization auto-tuning batch 2A.

Objective:
- Implement the Bayesian optimization outer loop using Optuna with TPE sampler
  and Hyperband pruner.
- Wire the inner-loop harness from 1A as the objective function.
- Implement SQLite-backed study storage for resume safety.
- Add structured logging for meta-optimization events.

Mandatory context:
- Read docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/shared-context.md first.
- Read the 1A prompt and verify 1A deliverables exist.
- Read Optuna documentation for TPE sampler and Hyperband pruner API:
  https://optuna.readthedocs.io/en/stable/

Primary scope:
- `src/robot_grasp/optimization/meta/optimizer.py` (NEW)
- `src/robot_grasp/optimization/meta/study.py` (NEW)
- `src/tests/test_meta_optimization_scoring.py` (NEW)

## Problem Analysis

### Why Optuna / TPE

1. **Tree-structured Parzen Estimator (TPE)** is the right surrogate for this
   problem because:
   - It handles mixed continuous/integer/categorical parameters natively.
   - It handles conditional parameters (e.g., `elite_count` depends on `pop_size`).
   - It is more robust than GP-based BO in moderate dimensions (10-15 params).
   - It scales well to 100+ trials.

2. **Hyperband pruner** provides early stopping:
   - We can report intermediate fitness after each generation of the inner loop.
   - Unpromising HP configs are stopped after e.g. 10/40 generations.
   - This saves 50-70% of compute for poor configurations.

3. **SQLite storage** enables:
   - Resume after crash or interruption.
   - Post-hoc analysis of all trials.
   - Parallel trial execution (multiple processes sharing the study).

### Optuna Integration Architecture

```python
import optuna

def create_meta_study(
    study_name: str,
    storage_path: str,
    meta_seed: int = 42,
) -> optuna.Study:
    """Create or load a meta-optimization study.

    Uses TPE sampler with multivariate=True for correlated HP modeling.
    Uses Hyperband pruner for early stopping of unpromising configurations.
    SQLite storage for resume safety.
    """
    sampler = optuna.samplers.TPESampler(
        seed=meta_seed,
        multivariate=True,
        n_startup_trials=10,  # random exploration before modeling
    )
    pruner = optuna.pruners.HyperbandPruner(
        min_resource=10,      # minimum inner-loop generations before pruning
        max_resource=40,      # full inner-loop generation budget
        reduction_factor=3,   # aggressive pruning
    )
    storage = f"sqlite:///{storage_path}"
    return optuna.create_study(
        study_name=study_name,
        storage=storage,
        sampler=sampler,
        pruner=pruner,
        direction="maximize",  # meta-score is higher = better
        load_if_exists=True,   # resume support
    )
```

## Implementation Plan

### Step 1: Create `src/robot_grasp/optimization/meta/optimizer.py`

Core meta-optimizer class:

```python
class MetaOptimizer:
    """Bayesian meta-optimizer for evolution strategy hyperparameters.

    Wraps Optuna TPE to optimize the hyperparameters of the inner-loop
    evolution strategy (CMA-ES / GA-Elite) for a specific robot configuration.

    Lifecycle:
        1. Create with robot XML path and meta-optimization config.
        2. Call optimize() to run the outer loop.
        3. Access best_hparams and study for results.

    Collaborators:
        meta.harness.evaluate_hparams — inner-loop evaluation
        meta.study — Optuna study creation and management
        meta.result — structured result types
    """

    def __init__(
        self,
        xml_path: str,
        meta_config: MetaConfig | None = None,
        study_name: str | None = None,
        storage_path: str | None = None,
    ):
        ...

    def optimize(
        self,
        n_trials: int = 50,
        timeout_s: float | None = None,
        n_jobs: int = 1,
    ) -> MetaOptimizationResult:
        """Run the meta-optimization outer loop.

        Args:
            n_trials: Maximum number of HP configurations to evaluate.
            timeout_s: Optional wall-time budget in seconds.
            n_jobs: Number of parallel trials (each trial runs inner optimization serially).

        Returns:
            MetaOptimizationResult with best HPs and convergence analysis.
        """
        ...

    def _objective(self, trial: optuna.Trial) -> float:
        """Optuna objective function for a single trial.

        1. Sample hyperparameters from the meta search space.
        2. Run inner optimization across N_SEEDS seeds.
        3. Report intermediate values for pruning.
        4. Return composite meta-score.
        """
        ...
```

### Step 2: Objective Function with Pruning

The objective function must support Hyperband pruning:

```python
def _objective(self, trial: optuna.Trial) -> float:
    hparams = self._sample_hparams(trial)

    # Run inner loop with intermediate reporting for pruning
    seed_results = []
    for seed_idx in range(self._meta_config.n_seeds):
        seed = self._meta_config.base_seed + trial.number * 100 + seed_idx

        result = run_inner_optimization(
            xml_path=self._xml_path,
            hparams=hparams,
            seed=seed,
            generations=self._meta_config.inner_generations,
            progress_callback=lambda gen, fit: self._report_intermediate(
                trial, gen, fit, seed_idx
            ),
        )
        seed_results.append(result)

        # Report intermediate meta-score for pruning after first seed
        if seed_idx == 0:
            intermediate_score = self._compute_meta_score_single(result)
            trial.report(intermediate_score, step=seed_idx)
            if trial.should_prune():
                raise optuna.TrialPruned()

    # Compute final aggregated meta-score
    meta_result = self._aggregate_seeds(seed_results, hparams)
    return self._compute_meta_score(meta_result)
```

### Step 3: Meta-Score Computation

```python
def _compute_meta_score(self, result: MetaEvaluationResult) -> float:
    """Compute composite meta-score from aggregated results.

    Score components (all normalized to comparable scales):
    1. Fitness quality: mean best fitness across seeds (dominant signal)
    2. Convergence speed: how quickly 90% of final fitness was reached
    3. Robustness: penalty for high variance across seeds
    """
    cfg = self._meta_config

    # Fitness quality (already negative, higher = better)
    fitness_score = result.mean_best_fitness

    # Convergence speed: normalize to [0, 1] where 1 = converged at gen 0
    max_gen = cfg.inner_generations
    conv_score = 1.0 - (result.mean_convergence_generation / max_gen)

    # Robustness: penalty proportional to cross-seed std
    # Scale by mean to make it relative
    if abs(result.mean_best_fitness) > 1e-10:
        cv = result.std_best_fitness / abs(result.mean_best_fitness)
    else:
        cv = 0.0
    robustness_penalty = min(cv, 1.0)  # cap at 1.0

    return (
        cfg.meta_weight_fitness * fitness_score
        + cfg.meta_weight_convergence * conv_score
        - cfg.meta_weight_robustness * robustness_penalty
    )
```

### Step 4: Create `src/robot_grasp/optimization/meta/study.py`

Study management utilities:

```python
def create_meta_study(
    study_name: str,
    storage_path: str,
    meta_seed: int = 42,
) -> optuna.Study:
    """Create or resume a meta-optimization study with TPE + Hyperband."""
    ...

def export_best_hparams(study: optuna.Study) -> dict:
    """Export the best trial's hyperparameters as a JSON-serializable dict.

    Output format is compatible with optimization_preferences_payload()
    so it can be directly loaded into the headless runner or UI.
    """
    ...

def study_summary(study: optuna.Study) -> dict:
    """Generate a summary of the meta-optimization study.

    Includes: n_trials, best_value, best_params, convergence_curve,
    parameter_importances.
    """
    ...
```

### Step 5: MetaConfig dataclass

```python
@dataclass
class MetaConfig:
    """Configuration for the meta-optimization outer loop.

    Controls the Bayesian optimization behavior, not the inner loop.
    """
    # Outer loop
    n_trials: int = 50
    n_seeds: int = 3
    base_seed: int = 42
    meta_seed: int = 42
    timeout_s: float | None = None

    # Inner loop (passed through to inner optimization)
    inner_generations: int = 40
    inner_scenarios: list[str] | None = None

    # Meta-score weights (must sum to reasonable values)
    meta_weight_fitness: float = 1.0
    meta_weight_convergence: float = 0.3
    meta_weight_robustness: float = 0.2

    # Search space tier control
    search_tier: int = 1  # 1=high-impact only, 2=+medium, 3=all
```

### Step 6: Tests (`src/tests/test_meta_optimization_scoring.py`)

Test cases:
1. `test_meta_score_higher_fitness_wins` — better inner fitness → higher meta-score
2. `test_meta_score_faster_convergence_wins` — faster convergence → higher meta-score (equal fitness)
3. `test_meta_score_robustness_penalty` — high cross-seed variance reduces score
4. `test_study_creation_sqlite` — study creates and resumes from SQLite
5. `test_study_export_format` — exported HPs match optimization preferences schema
6. `test_meta_config_defaults` — default MetaConfig is valid
7. `test_pruning_low_fitness_trial` — mock trial with bad first-seed result is pruned

Mock the inner loop for all tests. Only test the meta-optimizer logic.

## Validation

```bash
python -m pytest src/tests/test_meta_optimization_scoring.py -v
python -m pytest src/tests/test_meta_optimization_harness.py -v
```

## Deliverables

1. `src/robot_grasp/optimization/meta/optimizer.py`
2. `src/robot_grasp/optimization/meta/study.py`
3. Update `src/robot_grasp/optimization/meta/__init__.py` with public exports
4. `src/tests/test_meta_optimization_scoring.py`

## Checkpoint Summary Format

Report:
- Files created/modified with line counts.
- Test results (pass/fail counts).
- Any deviations from the plan and why.
- Optuna version compatibility notes.

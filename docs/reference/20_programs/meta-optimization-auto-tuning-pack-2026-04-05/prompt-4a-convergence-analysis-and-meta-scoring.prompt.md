---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, meta-optimization, convergence, diagnostics, scoring]
decision: 4A
---

# Prompt 4A — Convergence Analysis + Meta-Scoring Refinement

## Prompt Text

You are executing meta-optimization auto-tuning batch 4A.

Objective:
- Implement convergence diagnostics that detect stagnation, divergence, and
  premature convergence in inner-loop optimization runs.
- Refine the meta-scoring function with convergence-aware bonuses and penalties.
- Add generation-level intermediate reporting for Hyperband pruning.
- Generate diagnostic plots and JSON reports for post-hoc analysis.

Mandatory context:
- Read docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/shared-context.md first.
- Read the 1A-3A prompts and verify their deliverables exist.

Primary scope:
- `src/robot_grasp/optimization/meta/convergence.py` (NEW)
- `src/robot_grasp/optimization/meta/diagnostics.py` (NEW)
- Update `src/robot_grasp/optimization/meta/optimizer.py` (refined scoring)

## Problem Analysis

### Convergence Pathologies

The meta-optimizer must distinguish between HP configs that:

1. **Converge well**: Steady fitness improvement, low variance, reaches good solution.
2. **Converge prematurely**: Fast initial improvement that plateaus early at a
   suboptimal solution. Often caused by low step_scale or high elite_frac.
3. **Diverge**: Fitness oscillates or degrades. Often caused by high step_scale
   with low pop_size.
4. **Stagnate**: No meaningful improvement across generations. Often caused by
   poor fitness weight balance or insufficient population diversity.
5. **Converge slowly**: Good final solution but wastes compute budget. Often
   caused by low mean_lr or high pop_size without proportional generation budget.

Each pathology should receive a distinct meta-score penalty.

### Convergence Metrics

From the inner-loop fitness history `h = [h_0, h_1, ..., h_G]`:

```python
@dataclass(frozen=True)
class ConvergenceMetrics:
    """Convergence diagnostics for a single inner-loop run."""
    convergence_generation: int      # gen at which 90% of final fitness reached
    convergence_rate: float          # exponential rate constant (higher = faster)
    final_improvement_ratio: float   # h[-1] / h[0] (improvement over initial)
    stagnation_generations: int      # longest run of < 1% improvement
    max_regression: float            # largest single-generation fitness drop
    fitness_variance: float          # variance of fitness across last 25% of generations
    is_premature: bool               # converged before gen 10 with suboptimal fitness
    is_divergent: bool               # fitness worse at end than at 25% mark
    is_stagnant: bool                # > 50% of generations show < 1% improvement
```

## Implementation Plan

### Step 1: Create `src/robot_grasp/optimization/meta/convergence.py`

```python
"""Convergence analysis for inner-loop optimization trajectories.

Detects convergence pathologies and computes diagnostic metrics that
the meta-scoring function uses to penalize poor HP configurations.

Collaborators:
    meta.result — InnerOptimizationResult with fitness_history
    meta.optimizer — consumes ConvergenceMetrics for scoring
"""

def analyze_convergence(
    fitness_history: tuple[float, ...],
    generations: int,
) -> ConvergenceMetrics:
    """Analyze the convergence behavior of a fitness history trajectory.

    Args:
        fitness_history: Per-generation best fitness (higher = better).
        generations: Total generation budget (for relative comparisons).

    Returns:
        ConvergenceMetrics with pathology detection and rate estimation.
    """
    ...

def estimate_convergence_rate(fitness_history: tuple[float, ...]) -> float:
    """Estimate exponential convergence rate via log-linear regression.

    Fits ln(|fitness_gap|) = -rate * generation + intercept
    where fitness_gap = best_possible - current_fitness.

    Higher rate = faster convergence.
    Returns 0.0 if history is too short or non-convergent.
    """
    ...

def detect_stagnation(
    fitness_history: tuple[float, ...],
    threshold: float = 0.01,
) -> int:
    """Count the longest consecutive run of generations with < threshold relative improvement."""
    ...
```

### Step 2: Create `src/robot_grasp/optimization/meta/diagnostics.py`

Post-hoc analysis tools:

```python
"""Diagnostic reporting and visualization for meta-optimization studies.

Generates structured reports and optional plots summarizing:
- Per-trial convergence behavior
- Parameter importance rankings
- Cross-trial performance landscape
- Recommended HP configurations

Collaborators:
    meta.study — Optuna study access
    meta.convergence — per-trial convergence analysis
"""

def generate_meta_report(
    study: "optuna.Study",
    output_dir: str,
) -> dict:
    """Generate a comprehensive meta-optimization report.

    Creates:
    - meta_report.json: structured summary with best params, importances, convergence stats
    - convergence_curves.json: per-trial fitness trajectories for plotting
    - parameter_importance.json: fANOVA importance rankings

    Returns the report dict.
    """
    ...

def format_recommended_config(
    best_hparams: dict,
    study_summary: dict,
    xml_path: str,
) -> dict:
    """Format the recommended HP config for export.

    Output is directly compatible with run_headless_optimization.py --config.
    Includes metadata about the meta-optimization that produced it.
    """
    return {
        "meta_optimization": {
            "source_study": study_summary.get("study_name", ""),
            "n_trials": study_summary.get("n_trials", 0),
            "best_meta_score": study_summary.get("best_value", 0.0),
            "xml_path": xml_path,
            "timestamp": ...,
        },
        # Actual optimization preferences (compatible with headless runner)
        **best_hparams,
    }
```

### Step 3: Refine meta-scoring in optimizer.py

Update `_compute_meta_score()` with convergence-aware scoring:

```python
def _compute_meta_score(self, meta_result: MetaEvaluationResult) -> float:
    """Refined meta-score with convergence pathology penalties."""
    cfg = self._meta_config

    # Base fitness score
    fitness_score = meta_result.mean_best_fitness

    # Convergence speed bonus
    max_gen = cfg.inner_generations
    conv_speed = 1.0 - (meta_result.mean_convergence_generation / max_gen)

    # Robustness penalty (cross-seed variance)
    if abs(meta_result.mean_best_fitness) > 1e-10:
        cv = meta_result.std_best_fitness / abs(meta_result.mean_best_fitness)
    else:
        cv = 0.0
    robustness_penalty = min(cv, 1.0)

    # Convergence pathology penalties (from per-seed analysis)
    pathology_penalty = 0.0
    for result in meta_result.per_seed_results:
        metrics = analyze_convergence(result.fitness_history, cfg.inner_generations)
        if metrics.is_premature:
            pathology_penalty += 0.1  # premature convergence
        if metrics.is_divergent:
            pathology_penalty += 0.3  # divergence is heavily penalized
        if metrics.is_stagnant:
            pathology_penalty += 0.15 # stagnation
    pathology_penalty /= len(meta_result.per_seed_results)  # average across seeds

    return (
        cfg.meta_weight_fitness * fitness_score
        + cfg.meta_weight_convergence * conv_speed
        - cfg.meta_weight_robustness * robustness_penalty
        - pathology_penalty
    )
```

### Step 4: Intermediate reporting for Hyperband

Update the inner-loop harness to report per-generation metrics:

```python
# In harness.py, the progress_callback should report to Optuna
def _report_intermediate(
    self,
    trial: optuna.Trial,
    generation: int,
    best_fitness: float,
    seed_idx: int,
) -> None:
    """Report intermediate fitness for Hyperband pruning.

    Only reports from seed_idx=0 (first seed) to avoid duplicate steps.
    Optuna uses these to decide whether to prune the trial early.
    """
    if seed_idx == 0:
        trial.report(best_fitness, step=generation)
        if trial.should_prune():
            raise optuna.TrialPruned()
```

### Step 5: Tests

Test cases:
1. `test_convergence_rate_monotonic` — strictly improving history → positive rate
2. `test_stagnation_detection` — flat history detected as stagnant
3. `test_premature_convergence_detection` — early plateau flagged
4. `test_divergence_detection` — worsening fitness flagged
5. `test_meta_score_penalizes_pathologies` — pathological runs score lower
6. `test_report_generation_json` — report output is valid JSON with expected keys
7. `test_recommended_config_format` — output compatible with headless runner

## Validation

```bash
python -m pytest src/tests/test_meta_optimization_convergence.py -v
python -m pytest src/tests/test_meta_optimization_scoring.py -v
```

## Deliverables

1. `src/robot_grasp/optimization/meta/convergence.py`
2. `src/robot_grasp/optimization/meta/diagnostics.py`
3. Updated `src/robot_grasp/optimization/meta/optimizer.py`
4. `src/tests/test_meta_optimization_convergence.py`

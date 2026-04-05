---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, meta-optimization, inner-loop, harness, determinism]
decision: 1A
---

# Prompt 1A — Meta-Objective Function + Inner-Loop Harness

## Prompt Text

You are executing meta-optimization auto-tuning batch 1A.

Objective:
- Build a deterministic inner-loop optimization harness that the meta-optimizer
  calls to evaluate hyperparameter configurations.
- Define the structured result type that captures convergence metrics.
- Implement multi-seed aggregation for robust meta-evaluation.
- This is the foundation layer — everything else depends on this.

Mandatory context:
- Read docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for inner-loop architecture.
- Read src/robot_grasp/optimization/headless_runner.py to understand the current headless API.
- Read run/optimization/run_headless_optimization.py for CLI structure.

Primary scope:
- `src/robot_grasp/optimization/meta/__init__.py` (NEW)
- `src/robot_grasp/optimization/meta/harness.py` (NEW)
- `src/robot_grasp/optimization/meta/result.py` (NEW)
- `src/tests/test_meta_optimization_harness.py` (NEW)

## Problem Analysis

### Current Headless Runner Limitations

The existing headless runner (`run_headless_optimization.py`) is designed as a
CLI tool, not a programmatic API:
1. It parses CLI args and runs a monolithic session.
2. Results are written to files, not returned as structured objects.
3. There is no clean way to inject hyperparameters programmatically.
4. Seed management is implicit (single seed per run).

We need a thin wrapper that:
- Accepts a hyperparameter dict and XML path.
- Runs one complete inner optimization.
- Returns a structured result with fitness history, timing, and convergence metrics.
- Supports deterministic seeding.

### Multi-Seed Aggregation

A single optimization run is noisy due to:
- Stochastic initial populations.
- Contact dynamics variance in MuJoCo.
- Sensor noise model randomness.

Running 3+ seeds and aggregating results gives a robust estimate of HP quality.

## Implementation Plan

### Step 1: Create `src/robot_grasp/optimization/meta/__init__.py`

```python
"""Meta-optimization for automatic evolution strategy hyperparameter tuning.

Wraps the existing headless optimization pipeline to evaluate HP configurations
via Bayesian optimization. The inner loop runs unmodified — this module only
orchestrates evaluation and scoring.

Collaborators:
    robot_grasp.optimization.headless_runner — inner-loop execution
    robot_grasp.optimization.core.evolution — gene encoding and population logic
    robot_grasp.ui.runtime.shared.defaults — default HP constants
"""
```

### Step 2: Create `src/robot_grasp/optimization/meta/result.py`

Define a frozen dataclass for inner-loop results:

```python
from dataclasses import dataclass, field

@dataclass(frozen=True)
class InnerOptimizationResult:
    """Structured result from a single inner-loop optimization run.

    Captures the full convergence trajectory for meta-scoring.
    All fitness values use the inner-loop convention (negative = better tracking error).
    """
    best_fitness: float
    best_candidate: dict
    fitness_history: tuple[float, ...]     # per-generation best fitness
    mean_fitness_history: tuple[float, ...]  # per-generation population mean
    wall_time_s: float
    generations_run: int
    seed: int
    xml_path: str
    hparams: dict  # the HP config that was evaluated


@dataclass(frozen=True)
class MetaEvaluationResult:
    """Aggregated result across multiple seeds for one HP configuration.

    Used by the meta-optimizer to score a hyperparameter configuration.
    """
    mean_best_fitness: float
    std_best_fitness: float
    mean_convergence_generation: int   # generation at which 90% of final fitness reached
    mean_wall_time_s: float
    per_seed_results: tuple[InnerOptimizationResult, ...]
    hparams: dict
```

### Step 3: Create `src/robot_grasp/optimization/meta/harness.py`

This is the core harness. It must:

1. Accept an HP config dict and an XML path.
2. Build an optimization preferences payload by merging HP overrides with defaults.
3. Instantiate a headless optimization session with the merged config.
4. Run the optimization to completion.
5. Extract the convergence trajectory from the session's internal history.
6. Return an `InnerOptimizationResult`.

```python
def run_inner_optimization(
    xml_path: str,
    hparams: dict,
    seed: int,
    generations: int | None = None,
    scenarios: list[str] | None = None,
    progress_callback: Callable[[int, float], None] | None = None,
) -> InnerOptimizationResult:
    """Run a single inner-loop optimization with the given hyperparameters.

    Args:
        xml_path: Relative path to robot XML under data/assets/.
        hparams: Hyperparameter overrides (keys match optimization_* attribute names).
        seed: Random seed for deterministic reproduction.
        generations: Override generation count (for early-stopping evaluation).
        scenarios: Override scenario list. Defaults to inner-loop default.
        progress_callback: Called with (generation, best_fitness) after each generation.

    Returns:
        InnerOptimizationResult with full convergence trajectory.

    Note:
        This function does NOT modify the inner-loop optimization algorithm.
        It only configures and invokes the existing HeadlessOptimizationSession.
    """
```

Key implementation details:

a) **Config merging**: Start with the default optimization preferences payload
   (from `_optimization_preferences_payload()` defaults), then overlay `hparams`.
   Validate that all HP keys are recognized optimization preference keys.

b) **Seed injection**: Set `optimization_seed = seed` in the merged config.
   This makes population sampling, mutation, and evaluation deterministic.

c) **History extraction**: After the run completes, extract:
   - `best_fitness_history` from the session's per-generation tracking
   - `mean_fitness_history` from per-generation population averages
   - `best_candidate` from the final elite

d) **Isolation**: Each call should be fully independent. No shared state between
   calls. The headless session creates its own SharedState and PhysicsThread.

### Step 4: Multi-seed aggregation

```python
def evaluate_hparams(
    xml_path: str,
    hparams: dict,
    n_seeds: int = 3,
    base_seed: int = 42,
    generations: int | None = None,
    progress_callback: Callable[[int, int, float], None] | None = None,
) -> MetaEvaluationResult:
    """Evaluate an HP configuration across multiple seeds.

    Args:
        n_seeds: Number of independent seeds to run.
        base_seed: Starting seed. Seeds are base_seed, base_seed+1, ..., base_seed+n_seeds-1.
        progress_callback: Called with (seed_index, generation, best_fitness).

    Returns:
        MetaEvaluationResult with aggregated statistics.
    """
```

Convergence generation calculation:
```python
def _convergence_generation(fitness_history: tuple[float, ...], threshold: float = 0.9) -> int:
    """Find the first generation that reaches threshold fraction of final fitness.

    Since fitness is negative (lower abs = better), we use:
        converged when fitness >= threshold * final_fitness
        (for negative values, this means "within 10% of the best")
    """
    if not fitness_history:
        return 0
    final = fitness_history[-1]
    target = threshold * final  # for negative values, target is less negative
    for gen, fit in enumerate(fitness_history):
        if fit >= target:
            return gen
    return len(fitness_history) - 1
```

### Step 5: Tests (`src/tests/test_meta_optimization_harness.py`)

Test cases:
1. `test_inner_result_dataclass_frozen` — verify immutability
2. `test_convergence_generation_monotonic` — monotonically improving history converges at gen 0
3. `test_convergence_generation_late_improvement` — late jump detected correctly
4. `test_hparams_merge_preserves_defaults` — unspecified HPs use defaults
5. `test_hparams_merge_rejects_unknown_keys` — typos in HP names raise ValueError
6. `test_deterministic_seeds` — same seed → same result (mocked inner loop)
7. `test_multi_seed_aggregation` — correct mean/std across seeds (mocked)

For tests 6-7, mock the actual optimization run to avoid the full MuJoCo dependency.
Use a deterministic fake fitness function that respects seed for reproducibility testing.

## Validation

```bash
python -m pytest src/tests/test_meta_optimization_harness.py -v
```

Existing tests must still pass:
```bash
python -m pytest \
  src/tests/test_optimization_event_driven_eval.py \
  src/tests/test_optimization_fitness_components.py -q
```

## Deliverables

1. `src/robot_grasp/optimization/meta/__init__.py`
2. `src/robot_grasp/optimization/meta/result.py`
3. `src/robot_grasp/optimization/meta/harness.py`
4. `src/tests/test_meta_optimization_harness.py`

## Checkpoint Summary Format

Report:
- Files created/modified with line counts.
- Test results (pass/fail counts).
- Any deviations from the plan and why.
- Blocked items for next prompt.

---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, meta-optimization, search-space, constraints, conditionals]
decision: 3A
---

# Prompt 3A — Meta Search Space + Constraint System

## Prompt Text

You are executing meta-optimization auto-tuning batch 3A.

Objective:
- Define the structured meta search space with tiered parameter selection.
- Implement robot-aware conditional constraints (e.g., `elite_count < pop_size`).
- Add parameter importance analysis to guide future search space refinement.
- Implement proper scaling and normalization for the meta search space.

Mandatory context:
- Read docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/shared-context.md first.
- Read the 1A and 2A prompts and verify their deliverables exist.
- Read src/robot_grasp/ui/runtime/shared/defaults.py for all optimization constants.

Primary scope:
- `src/robot_grasp/optimization/meta/search_space.py` (NEW)
- `src/robot_grasp/optimization/meta/constraints.py` (NEW)
- Update `src/robot_grasp/optimization/meta/optimizer.py` (wire search space)

## Problem Analysis

### Why Careful Search Space Design Matters

The meta search space has several non-trivial properties:

1. **Conditional dependencies**: `elite_count` must be < `pop_size`.
   `cov_lr` is only relevant when algorithm is `cmaes_cov`.
   `mutation_std_ratio` is only relevant when algorithm is `ga_elite`.

2. **Scale heterogeneity**: `pop_size` is integer [4, 48], `cov_reg` is
   log-scale [1e-7, 1e-3], `mean_lr` is linear [0.1, 1.0].

3. **Interaction effects**: `step_scale` and `elite_frac` interact strongly —
   high step_scale with low elite_frac causes divergence.
   `pop_size` and `elite_count` interact — elite_count/pop_size ratio matters.

4. **Robot-aware priors**: A compliant gripper with soft tips may benefit from
   larger populations (more exploration of material space), while a rigid gripper
   with fewer material degrees of freedom may converge with smaller populations.

### Optuna Parameter Specification

Optuna supports:
- `trial.suggest_int(name, low, high, step=None, log=False)`
- `trial.suggest_float(name, low, high, step=None, log=False)`
- `trial.suggest_categorical(name, choices)`

Conditional parameters are naturally handled by only suggesting them when
the condition is met (Optuna's TPE handles missing parameters gracefully).

## Implementation Plan

### Step 1: Create `src/robot_grasp/optimization/meta/search_space.py`

```python
"""Meta search space definition for evolution strategy hyperparameters.

Defines tiered parameter spaces with robot-aware constraints.
Each tier adds more parameters to the search space at the cost of
requiring more meta-optimization trials for convergence.

Collaborators:
    meta.optimizer — consumes search space definitions
    meta.constraints — validates sampled configurations
    defaults — provides default values and valid ranges
"""

from dataclasses import dataclass, field
from typing import Any

import optuna


@dataclass(frozen=True)
class MetaParameter:
    """Definition of a single meta search space parameter."""
    name: str                    # matches optimization_* attribute name
    param_type: str              # "int", "float", "categorical", "log_float"
    low: float | None = None
    high: float | None = None
    choices: tuple | None = None
    default: Any = None
    tier: int = 1                # 1=high, 2=medium, 3=low impact
    condition: str | None = None # conditional dependency expression
    description: str = ""


# Tier 1: High-impact parameters (always included)
TIER_1_PARAMS = (
    MetaParameter(
        name="optimization_pop_size",
        param_type="int", low=4, high=48, default=8, tier=1,
        description="Population size. Larger = more exploration, slower generations.",
    ),
    MetaParameter(
        name="optimization_cma_step_scale",
        param_type="log_float", low=0.05, high=2.0, default=0.35, tier=1,
        condition="algorithm == cmaes_cov",
        description="CMA sampling spread. Controls exploration vs exploitation.",
    ),
    MetaParameter(
        name="optimization_cma_mean_lr",
        param_type="float", low=0.1, high=1.0, default=0.60, tier=1,
        condition="algorithm == cmaes_cov",
        description="Mean update learning rate. High = aggressive tracking.",
    ),
    MetaParameter(
        name="optimization_cma_cov_lr",
        param_type="float", low=0.05, high=0.8, default=0.30, tier=1,
        condition="algorithm == cmaes_cov",
        description="Covariance adaptation speed.",
    ),
    MetaParameter(
        name="optimization_cma_elite_frac",
        param_type="float", low=0.1, high=0.7, default=0.35, tier=1,
        condition="algorithm == cmaes_cov",
        description="Fraction of population used for covariance update.",
    ),
    MetaParameter(
        name="optimization_elite_count",
        param_type="int", low=1, high=24, default=2, tier=1,
        condition="elite_count < pop_size",
        description="Number of elite candidates preserved. Clamped to < pop_size.",
    ),
)

# Tier 2: Medium-impact parameters
TIER_2_PARAMS = (
    MetaParameter(
        name="optimization_fitness_error_weight",
        param_type="float", low=0.5, high=5.0, default=1.0, tier=2,
        description="Force tracking error penalty weight.",
    ),
    MetaParameter(
        name="optimization_fitness_overshoot_weight",
        param_type="float", low=0.1, high=3.0, default=0.60, tier=2,
        description="Overshoot penalty weight.",
    ),
    MetaParameter(
        name="optimization_fitness_stability_weight",
        param_type="float", low=0.05, high=2.0, default=0.20, tier=2,
        description="Force variance penalty weight.",
    ),
    MetaParameter(
        name="optimization_fitness_ideal_input_similarity_weight",
        param_type="float", low=0.1, high=2.0, default=0.35, tier=2,
        description="Ideal input tracking weight.",
    ),
    MetaParameter(
        name="optimization_cma_category_mutation_prob",
        param_type="float", low=0.05, high=0.5, default=0.20, tier=2,
        condition="algorithm == cmaes_cov",
        description="Probability of flipping categorical genes.",
    ),
    MetaParameter(
        name="optimization_eval_duration_s",
        param_type="float", low=1.0, high=5.0, default=2.0, tier=2,
        description="Per-candidate simulation duration. Longer = more accurate fitness.",
    ),
)

# Tier 3: Low-impact parameters (fixed unless explicitly requested)
TIER_3_PARAMS = (
    MetaParameter(
        name="optimization_cma_cov_reg",
        param_type="log_float", low=1e-7, high=1e-3, default=1e-5, tier=3,
        condition="algorithm == cmaes_cov",
        description="Covariance regularization floor.",
    ),
    MetaParameter(
        name="optimization_fitness_command_effort_weight",
        param_type="float", low=0.0, high=0.5, default=0.05, tier=3,
        description="Control effort penalty.",
    ),
    MetaParameter(
        name="optimization_fitness_noise_quality_weight",
        param_type="float", low=0.0, high=1.0, default=0.15, tier=3,
        description="Noise quality penalty.",
    ),
    MetaParameter(
        name="optimization_algorithm",
        param_type="categorical", choices=("cmaes_cov", "ga_elite"),
        default="cmaes_cov", tier=3,
        description="Evolution algorithm. CMA-ES almost always better.",
    ),
    MetaParameter(
        name="optimization_mutation_std_ratio",
        param_type="float", low=0.05, high=0.5, default=0.15, tier=3,
        condition="algorithm == ga_elite",
        description="GA-Elite mutation standard deviation ratio.",
    ),
)


def get_search_space(tier: int = 1) -> tuple[MetaParameter, ...]:
    """Return all meta-parameters up to and including the specified tier."""
    all_params = TIER_1_PARAMS + TIER_2_PARAMS + TIER_3_PARAMS
    return tuple(p for p in all_params if p.tier <= tier)


def suggest_hparams(trial: optuna.Trial, tier: int = 1) -> dict:
    """Sample hyperparameters from the meta search space using Optuna trial.

    Handles conditional dependencies and constraint enforcement.
    Returns a dict of optimization_* keys with sampled values.
    """
    params = get_search_space(tier)
    hparams = {}

    # First pass: sample non-conditional parameters
    # Algorithm choice determines which conditional params are active
    algorithm = "cmaes_cov"  # default
    for p in params:
        if p.name == "optimization_algorithm":
            algorithm = trial.suggest_categorical(p.name, list(p.choices))
            hparams[p.name] = algorithm
            break

    pop_size = None
    for p in params:
        if p.name == "optimization_algorithm":
            continue  # already sampled

        # Check conditions
        if p.condition:
            if "cmaes_cov" in p.condition and algorithm != "cmaes_cov":
                continue
            if "ga_elite" in p.condition and algorithm != "ga_elite":
                continue

        # Sample parameter
        if p.param_type == "int":
            value = trial.suggest_int(p.name, p.low, p.high)
        elif p.param_type == "float":
            value = trial.suggest_float(p.name, p.low, p.high)
        elif p.param_type == "log_float":
            value = trial.suggest_float(p.name, p.low, p.high, log=True)
        elif p.param_type == "categorical":
            value = trial.suggest_categorical(p.name, list(p.choices))
        else:
            raise ValueError(f"Unknown param type: {p.param_type}")

        hparams[p.name] = value

        if p.name == "optimization_pop_size":
            pop_size = value

    # Post-sampling constraint enforcement
    if pop_size is not None and "optimization_elite_count" in hparams:
        hparams["optimization_elite_count"] = min(
            hparams["optimization_elite_count"],
            max(1, pop_size // 2),
        )

    return hparams
```

### Step 2: Create `src/robot_grasp/optimization/meta/constraints.py`

```python
"""Constraint validation for meta search space configurations.

Ensures sampled hyperparameter configurations are physically valid
and internally consistent before running expensive inner-loop evaluations.
"""

def validate_hparams(hparams: dict) -> tuple[bool, list[str]]:
    """Validate a hyperparameter configuration.

    Returns (is_valid, list_of_violation_messages).
    """
    violations = []

    pop_size = hparams.get("optimization_pop_size", 8)
    elite_count = hparams.get("optimization_elite_count", 2)

    if elite_count >= pop_size:
        violations.append(
            f"elite_count ({elite_count}) must be < pop_size ({pop_size})"
        )

    algorithm = hparams.get("optimization_algorithm", "cmaes_cov")
    if algorithm == "cmaes_cov":
        elite_frac = hparams.get("optimization_cma_elite_frac", 0.35)
        effective_elite_n = max(1, round(pop_size * elite_frac))
        if effective_elite_n < 2:
            violations.append(
                f"elite_frac ({elite_frac}) with pop_size ({pop_size}) "
                f"yields < 2 elite for covariance update"
            )

    # Fitness weight sanity: at least error_weight should be non-trivial
    error_w = hparams.get("optimization_fitness_error_weight", 1.0)
    if error_w < 0.1:
        violations.append(
            f"error_weight ({error_w}) is dangerously low — "
            f"optimizer may ignore force tracking entirely"
        )

    return len(violations) == 0, violations
```

### Step 3: Wire search space into MetaOptimizer

Update `optimizer.py` `_objective()` to use `suggest_hparams()` and `validate_hparams()`.

### Step 4: Parameter importance analysis

After meta-optimization completes, compute parameter importances:

```python
def compute_parameter_importance(study: optuna.Study) -> dict[str, float]:
    """Compute fANOVA-based parameter importance from completed study.

    Returns dict of parameter_name → importance_fraction (sums to 1.0).
    Requires >= 10 completed trials for meaningful results.
    """
    if len(study.trials) < 10:
        return {}
    importance = optuna.importance.get_param_importances(study)
    return dict(importance)
```

### Step 5: Tests

Test cases:
1. `test_tier_1_params_always_present` — tier 1 returns correct parameters
2. `test_tier_inclusion_cumulative` — tier 2 includes tier 1
3. `test_conditional_cmaes_only` — CMA params not suggested when GA selected
4. `test_elite_count_clamped` — elite_count enforced < pop_size
5. `test_constraint_validator_catches_violations` — known-bad configs rejected
6. `test_log_scale_params_positive` — log-scale params always > 0
7. `test_suggest_hparams_reproducible` — same trial seed → same params

## Validation

```bash
python -m pytest src/tests/test_meta_optimization_search_space.py -v
python -m pytest src/tests/test_meta_optimization_scoring.py -v
```

## Deliverables

1. `src/robot_grasp/optimization/meta/search_space.py`
2. `src/robot_grasp/optimization/meta/constraints.py`
3. Updated `src/robot_grasp/optimization/meta/optimizer.py`
4. `src/tests/test_meta_optimization_search_space.py`

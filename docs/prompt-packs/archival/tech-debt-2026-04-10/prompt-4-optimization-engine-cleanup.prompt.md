---
type: prompt
status: active
updated: 2026-04-10
tags: [tech-debt, optimization, cma-es, fitness, validation]
depends-on: [prompt-1-shared-state-decomposition]
---

# Prompt 4 -- Optimization Engine and Evolution Cleanup

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/optimization/core/fitness.py` (focus on `compute_fitness_score`),
> `src/robot_grasp/optimization/core/engine.py` (lines 102-293, candidate generation/mutation; lines 300-444, `cmaes_next_population`),
> `src/robot_grasp/optimization/core/evolution.py` (lines 277-300, vector conversion; lines 311-320, `psd_covariance`),
> `src/robot_grasp/optimization/core/defaults.py` (lines 36-103, pass-through aliases).

## Objective

Fix the critical NaN propagation bug in fitness computation, add input validation
to gene vector operations, decompose the 144-line CMA-ES function, pre-resolve
repeated config flags, and clean up the defaults chain.

## Background

`compute_fitness_score` calls `np.mean(force_errors)` without an emptiness guard
-- an empty array produces NaN that silently corrupts the entire fitness score.
Gene vector conversion silently truncates on dimension mismatch. The
`cmaes_next_population` function is 144 lines mixing adaptation, sampling, and
categorical mutation. The pattern `bool(material_cfg.get("enabled", True))` is
evaluated 26 times across `engine.py` and `evolution.py`.

## What to Implement

### 1. Fix `np.mean` on potentially empty `force_errors`

In `fitness.py`, `compute_fitness_score`, add the same emptiness guard used for
all other sequences:

```python
tracking_score = float(np.mean(force_errors)) if force_errors else 0.0
```

Add a guard against all-zero fitness weights:
```python
total_weight = sum(weights.values())
if total_weight < 1e-12:
    log_event("fitness_degenerate_weights", level="WARNING")
    return 0.0
```

### 2. Add gene vector/spec dimension validation

In `evolution.py`, `candidate_to_vector` and `vector_to_candidate`:

```python
def candidate_to_vector(candidate: dict, specs: list[GeneSpec]) -> np.ndarray:
    if not specs:
        raise ValueError("Empty gene spec list")
    # ... existing logic

def vector_to_candidate(arr: np.ndarray, specs: list[GeneSpec]) -> dict:
    if arr.size != len(specs):
        raise ValueError(
            f"Gene vector size {arr.size} does not match spec count {len(specs)}"
        )
    # ... existing logic (remove the silent truncation `if idx >= arr.size: break`)
```

### 3. Add inverted range validation

In `engine.py`, `random_candidate` and `mutate_candidate`, validate range tuples:

```python
def _validate_range(name: str, lo: float, hi: float) -> None:
    if lo > hi:
        raise ValueError(f"Inverted range for {name}: [{lo}, {hi}]")
```

Call before any `np.clip` or `rng.uniform` on `young_range`, `damping_range`,
`poisson_range`.

### 4. Decompose `cmaes_next_population` (144 lines → 3 functions)

```python
def _cmaes_adapt_distribution(
    elites: list[dict],
    gene_specs: list[GeneSpec],
    prev_mean: np.ndarray | None,
    prev_cov: np.ndarray | None,
    sigma: float,
) -> tuple[np.ndarray, np.ndarray, float]:
    """CMA-ES mean and covariance adaptation step."""

def _cmaes_sample_children(
    mean: np.ndarray,
    cov: np.ndarray,
    sigma: float,
    n_children: int,
    gene_specs: list[GeneSpec],
    rng: np.random.Generator,
) -> list[np.ndarray]:
    """Sample new candidate vectors from the adapted distribution."""

def _cmaes_categorical_mutation(
    children: list[dict],
    elites: list[dict],
    mutation_prob: float,
    material_cfg: dict,
    controller_cfg: dict,
    rng: random.Random,
) -> list[dict]:
    """Apply categorical mutations (sensor, material, controller type)."""
```

### 5. Pre-resolve repeated config flags

At the top of `random_candidate`, `mutate_candidate`, and `cmaes_next_population`,
resolve the enable flags once and pass them through:

```python
material_enabled = bool(material_cfg.get("enabled", True))
material_mode = material_cfg.get("mode", "preset")
controller_enabled = bool(controller_cfg.get("enabled", False))
```

This eliminates the 26 repeated `bool(material_cfg.get(...))` evaluations.

### 6. Eliminate redundant `clip_candidate` calls

In `mutate_candidate`, remove the `clip_candidate(out)` call at line 269 since
the subsequent lines 271-289 perform field-specific clipping that supersedes the
generic clip. Keep only the final `clip_candidate` call.

In `cmaes_next_population`, clip only once after all mutations are applied.

### 7. Batch per-individual lock acquisitions

In `evolution.py`, `record_optimization_individual_evolution`, accumulate the
updates in a local list and acquire the lock once to flush them:

```python
def record_optimization_individual_evolution(
    state: SharedState,
    records: list[dict],  # batch of (generation, candidate, fitness) records
) -> None:
    with state.lock:
        for rec in records:
            # ... append to deques
```

### 8. Clean up defaults pass-through chain

In `optimization/core/defaults.py`, remove the ~80 pass-through aliases that
simply re-export from `control_defaults` (lines 36-103). Have callers import
directly from `robotics.control.defaults`. Keep only optimization-specific
constants (population size, generation count, mutation rates, convergence params).

### 9. Name hard-coded mutation probabilities

Replace bare literals with named constants:

```python
# At module level in engine.py
GA_SENSOR_GROUP_MUTATION_PROB = 0.2
GA_SENSOR_FAMILY_MUTATION_PROB = 0.2
GA_SCENARIO_MUTATION_PROB = 0.3
GA_CONTROLLER_TYPE_MUTATION_PROB = 0.2
GA_FILTER_METHOD_MUTATION_PROB = 0.2
```

### 10. Move convergence constants to defaults

Move `CONVERGENCE_FITNESS_TOLERANCE`, `CONVERGENCE_PATIENCE`, etc. from
`engine.py` module-level to `defaults.py` so they follow the same resolution
pattern as all other optimization parameters.

## Tests

Modify existing test files:

```python
# In test_optimization_fitness_components.py
def test_empty_force_errors_returns_zero_not_nan():
    score = compute_fitness_score(force_errors=[], ...)
    assert not math.isnan(score)

def test_all_zero_weights_returns_zero():
    score = compute_fitness_score(weights={k: 0.0 for k in WEIGHT_KEYS}, ...)
    assert score == 0.0
```

```python
# In test_optimization_scenario_sampling.py (or new)
def test_vector_to_candidate_dimension_mismatch_raises():
    with pytest.raises(ValueError, match="does not match"):
        vector_to_candidate(np.array([0.5, 0.5]), specs_of_length_3)

def test_inverted_range_raises():
    with pytest.raises(ValueError, match="Inverted range"):
        random_candidate(..., young_range=(1e5, 1e3))
```

## Verification

```bash
python -m pytest src/tests/test_optimization_fitness_components.py src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_scenario_sampling.py src/tests/test_optimization_convergence_detection.py src/tests/test_optimization_cross_validation.py -q
python -m pytest src/tests/test_layer_constraints.py -q
```

## Checkpoint Summary

- [ ] `np.mean(force_errors)` guarded against empty input
- [ ] All-zero fitness weights produce 0.0 with warning
- [ ] Gene vector dimension mismatch raises `ValueError`
- [ ] Inverted ranges raise `ValueError`
- [ ] `cmaes_next_population` decomposed into 3 focused functions
- [ ] Config flags pre-resolved (26 duplicate evaluations eliminated)
- [ ] Redundant `clip_candidate` calls removed
- [ ] Per-individual lock acquisitions batched per generation
- [ ] 80 pass-through aliases removed from optimization defaults
- [ ] Mutation probabilities named as constants
- [ ] Convergence constants moved to defaults
- [ ] All existing tests pass; new validation tests pass

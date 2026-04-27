---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, refactor, decomposition]
depends-on: [prompt-1]
---

# Prompt 4 -- Engine Decomposition

> **Read first:** `shared-context.md`, audit section 1.3 row 4,
> `src/robot_grasp/optimization/core/engine.py` in full
> (`cmaes_next_population` ~150 lines, `mutate_candidate` ~110 lines).
> Prompt 1's tests must already be green.

## Objective

Split the two oversized functions into smaller, single-purpose helpers
without changing observable behaviour. The CMA-ES math regression suite
from prompt 1 is the safety net.

## Target decomposition

`cmaes_next_population` -> orchestrator that calls:
  - `_select_elites(population, fitnesses, elite_frac)` -> `(elite_idx, elite_genomes)`
  - `_update_cmaes_mean(prev_mean, elite_mean, mean_lr)` -> `mean`
  - `_update_cmaes_covariance(prev_cov, elite_genomes, new_mean, cov_lr, diag_floor)` -> `cov`
  - `_sample_offspring(mean, cov, step_scale, n_offspring, rng)` -> `np.ndarray`
  - `_decode_and_mutate_offspring(offspring_vec, base_candidate, specs, mut_cfg, ...)` -> `list[dict]`
  - `_record_telemetry(state, mean, cov, ...)`

`mutate_candidate` -> dispatcher that calls:
  - `_mutate_continuous_genes(candidate, specs, sigma, rng)`
  - `_mutate_categorical_gene(candidate, key, options, prob, rng)` (called per categorical)
  - `_mutate_noise_quality_preset(candidate, cfg, rng)` (extracted today)
  - `_clip_after_mutation(candidate)`

## Constraints

- No behavioural change. Prompt 1's tests must pass byte-identically with
  the same RNG seed.
- Each new helper <50 lines.
- No new public API on `engine.py` -- helpers are module-private (`_`-prefixed).
- Type-annotate the helpers' signatures.

## Files

- `src/robot_grasp/optimization/core/engine.py` only.

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_cmaes_math_invariants.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or cmaes or evolution or fitness or cross_validation" -q
```

## Out of scope

- Behavioural changes (categorical encoding, mixed-integer, etc.).
- File splits (keeping `engine.py` as one file is fine if it stays <1000 lines).

---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, cmaes, tests, regression]
depends-on: []
---

# Prompt 1 -- CMA-ES Math Regression Suite

> **Read first:** `shared-context.md`,
> `docs/reports/optimization-audit-2026-04-27.md` section 2.2,
> `src/robot_grasp/optimization/core/engine.py` (`cmaes_next_population`,
> ~150 lines around the breeding section), and
> `src/robot_grasp/optimization/core/evolution.py:295-340` (encode/decode +
> `psd_covariance`, `covariance_condition_number`).

## Objective

Add a regression test module that locks the mathematical invariants of the
hand-rolled CMA-ES update. No tests today cover the math directly -- only the
fitness components and the convergence detector.

## What to verify

1. **Mean update is convex combination.** With `mean_lr = α`, the new mean is
   `(1-α) m + α m̄_elite`. Build a deterministic generation, compute the
   elite mean by hand, and assert equality to within `1e-12`.
2. **Covariance update is PSD.** After `cmaes_next_population`, the returned
   covariance must satisfy `np.linalg.eigvalsh(C).min() >= diag_floor - 1e-12`.
   Test on a degenerate elite set where every elite is identical (rank-0
   sample covariance) -- the floor must save it.
3. **Symmetry.** The covariance must equal its transpose to `1e-12`.
4. **Isotropy under no selection.** When `elite_frac = 1.0` (all candidates
   are "elite") and the fitness landscape is flat, the covariance should
   converge towards the sample covariance of the population, not collapse to
   zero. Assert `det(C)` does not decay below the floor over 20 generations.
5. **Mean walks toward better fitness.** Build a simple quadratic fitness in
   the normalised vector space (`f(u) = -||u - u*||^2`), run 30 generations
   with `pop_size=32, elite_frac=0.25, mean_lr=0.5, cov_lr=0.2`, and assert
   the final mean is closer to `u*` than the initial mean by at least 10x.
6. **Condition-number telemetry.** `covariance_condition_number(C)` should
   stay below `1e8` across the run from (5).
7. **Deterministic with fixed RNG.** Seed `np.random.default_rng(42)`, run
   the same 5 generations twice, assert byte-identical mean and covariance.

## Files

- `src/tests/test_cmaes_math_invariants.py` (new).
- No production-code edits unless a bug is found; if found, fix narrowly and
  add a regression case.

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_cmaes_math_invariants.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or cmaes or evolution or fitness" -q
```

## Out of scope

- Refactoring `cmaes_next_population`. That belongs to prompt 4.
- Performance benchmarking.

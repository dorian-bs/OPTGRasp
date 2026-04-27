---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, cmaes, integer, mixed-integer]
depends-on: [prompt-1, prompt-4]
---

# Prompt 6 -- Mixed-Integer CMA-ES

> **Read first:** `shared-context.md`, audit sections 2.1 and 1.3 row 9,
> `src/robot_grasp/optimization/core/evolution.py` (`continuous_gene_specs`,
> `vector_to_candidate`), `src/robot_grasp/optimization/variables/registry.py`
> (`CONTROLLER_INTEGER_GENES`).

## Objective

Replace the round-on-decode strategy for integer genes (`mpc_horizon`,
`controller_sampling_rate_hz`) with a proper mixed-integer CMA-ES variant
that prevents the rounding-induced bias on the mean and the inflated
effective covariance.

## Approach

Implement Hansen's "integer mutation step-size lower bound" trick:

For each integer gene `i` with bounds `(lo, hi)`:
  - Maintain a per-gene effective sigma `σ_i_eff` clamped from below by
    `1.0 / (hi - lo)` in normalised space, so the search granularity is
    at least one integer step.
  - When sampling, draw a continuous offspring from the CMA distribution,
    then deterministically round to the nearest integer.
  - When updating the covariance from elites, use the *unrounded*
    pre-decode positions to avoid double-discretisation.

To do this cleanly we need the elite "genome" passed back by the
orchestrator to be the unrounded vector, not the decoded dict. Today the
orchestrator stores decoded dicts and re-encodes them via
`candidate_to_vector`, which round-trips through the integer rounding.
Track a parallel `last_sampled_vector` per individual.

## Spec

1. Add `INTEGER_GENE_SIGMA_FLOOR` helper in `evolution.py`.
2. Modify `cmaes_next_population` to receive elite vectors directly when
   available (fall back to re-encoding for the first generation).
3. Plumb the per-individual sampled vector through the orchestrator and
   the parallel worker payload. Today the worker returns
   `(fitness, metrics)`; extend to `(fitness, metrics, sampled_vector)`.
4. Add per-gene `σ_eff` clamp at sample time.

## Files

- `src/robot_grasp/optimization/core/engine.py`.
- `src/robot_grasp/optimization/core/evolution.py`.
- `src/robot_grasp/ui/dashboard/analysis/orchestration.py`.
- `src/robot_grasp/ui/dashboard/analysis/workers.py` (if the parallel
  worker payload changes).

## Tests

- `src/tests/test_mixed_integer_cmaes.py`:
  - Synthetic 1-D integer landscape `f(n) = -|n - 7|` with n in [0, 20].
    Optimiser converges to 7 within 30 generations using pop=16.
  - σ-floor prevents collapse on a single integer.
  - Continuous-gene behaviour unchanged on a pure-continuous landscape
    (regression against prompt 1's quadratic test).

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_mixed_integer_cmaes.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or cmaes or evolution or fitness or cross_validation" -q
```

## Out of scope

- Non-uniform integer step sizes per gene from a user prior.
- Categorical encoding (prompt 5).

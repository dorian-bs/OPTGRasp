---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, ga, evolution]
depends-on: [prompt-1]
---

# Prompt 2 -- Faithful (μ, λ)-GA Implementation

> **Read first:** `shared-context.md`, audit section 1.3 row 6,
> `src/robot_grasp/optimization/core/engine.py` (`mutate_candidate`,
> elite-selection branch in the GA path), and the GA branch in
> `src/robot_grasp/ui/dashboard/analysis/orchestration.py` (around the line
> that switches on `optimization_algorithm == "ga"`).

## Objective

Replace the current "GA" path -- which is elite copy + Bernoulli mutation --
with a textbook (μ, λ) generational GA: tournament selection, BLX-α
crossover for continuous genes, and uniform crossover for categoricals.

## Behaviour today

- Sort by fitness, take top-μ elites.
- Each child is a clone of an elite with per-gene mutation.
- No crossover. No tournament. No diversity preservation.

## Target behaviour

1. **Selection:** k=3 tournament (configurable via
   `optimization_ga_tournament_k`, default 3) -- pick `λ` parent pairs.
2. **Crossover:**
   - Continuous genes: BLX-α with α=0.3 (configurable
     `optimization_ga_blx_alpha`).
   - Integer genes: round the BLX result and clip.
   - Categorical genes: uniform crossover (per-gene 50/50 from either
     parent).
3. **Mutation:** keep the existing per-gene Gaussian mutation for continuous
   genes (`mutate_candidate`) and Bernoulli flip for categoricals, but
   apply *after* crossover, not in place of it.
4. **Elitism:** keep the top `e = ceil(elite_keep_frac * pop)` parents
   verbatim (configurable `optimization_ga_elite_keep_frac`, default 0.05).
5. **Naming:** keep canonical token `ga`. Do not introduce sub-tokens.

## Files

- `src/robot_grasp/optimization/core/engine.py` -- add
  `ga_next_population(...)` next to `cmaes_next_population`. Keep
  `mutate_candidate` for reuse but call it as the *mutation step only*.
- `src/robot_grasp/optimization/core/defaults.py` -- new constants for
  tournament k, BLX α, elite-keep fraction, with min/max guards.
- `src/robot_grasp/ui/dashboard/analysis/orchestration.py` -- swap the GA
  branch to call `ga_next_population`.
- `src/robot_grasp/ui/runtime/shared/state.py` -- new fields for the three
  knobs. Persistence delta-from-defaults handles backwards compat.
- `src/robot_grasp/ui/dashboard/interaction/layout.py` -- expose the three
  knobs in the GA settings sub-tree.

## Tests

- `src/tests/test_ga_lambda_mu.py` (new):
  - Tournament selection picks higher-fitness parents more often than
    chance (statistical test with seeded RNG).
  - BLX-α crossover output stays within the convex hull plus α-extension.
  - Uniform categorical crossover yields each parent's value 50/50 over
    many trials.
  - Elitism preserves the global best across generations on a quadratic
    landscape.
- Extend `test_optimization_algorithm_naming.py` with a smoke run.

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_ga_lambda_mu.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or ga or evolution or fitness" -q
```

## Out of scope

- Adaptive parameter control (self-adaptive σ, etc.).
- Multi-objective GA -- that is prompt 3.

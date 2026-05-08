---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, validation, regression, harness]
depends-on: [prompt-1, prompt-2, prompt-3, prompt-4, prompt-5, prompt-6, prompt-7]
---

# Prompt 8 -- End-to-End Validation Harness

> **Read first:** `shared-context.md`, all prior prompts in this pack,
> `run/optimization/run_headless_optimization.py`,
> `src/tests/test_optimization_runtime_speed_scale.py` for the existing
> headless smoke pattern.

## Objective

Add an opt-in nightly-style regression harness that runs short headless
optimisations against fixed-seed reference scenarios and checks that the
fitness curve, Pareto archive, and BOM output have not regressed beyond
documented tolerances. Designed to catch silent quality drops introduced
by future refactors of the engine.

## Spec

1. **Reference scenarios.** Three configs under
   `data/control_profiles/setup_recipes/regression/`:
   - `regression_pid_baseline.json` (5 generations, pop 16, PID only)
   - `regression_mpc_horizon.json` (5 generations, pop 16, MPC search)
   - `regression_cost_aware.json` (cost weight 1.0, noise preset
     coevolved)
2. **Tolerances file.** `data/regression/optimization_tolerances.json`
   with one entry per scenario:
   ```json
   {"final_best_fitness_min": -3.5, "final_best_fitness_max": -0.5,
    "best_cost_usd_max": 250.0,
    "pareto_size_min": 3}
   ```
3. **Test module.** `src/tests/test_optimization_regression_harness.py`,
   marked `@pytest.mark.slow` and `@pytest.mark.subprocess`. Each test
   spawns the headless runner with `seed=42` and asserts the saved
   payload meets the tolerances.
4. **CLI entry.** A thin `run/validation/run_optimization_regression.py`
   wrapper that runs all three scenarios sequentially and prints a
   PASS/FAIL summary; not invoked from CI by default.

## Files

- `data/control_profiles/setup_recipes/regression/*.json` (new).
- `data/regression/optimization_tolerances.json` (new).
- `src/tests/test_optimization_regression_harness.py` (new).
- `run/validation/run_optimization_regression.py` (new).

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_optimization_regression_harness.py -q -m slow
PYTHONPATH=src python run/validation/run_optimization_regression.py
```

## Out of scope

- Wiring this into CI (decision belongs to the user).
- Long, multi-hour reference runs.

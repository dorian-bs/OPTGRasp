---
type: prompt-pack-context
status: active
updated: 2026-04-27
tags: [optimization, cmaes, ga, cost-aware, refactor]
---

# Optimisation Overhaul -- Shared Context

## Purpose

Follow-up improvements to the optimisation subsystem that were deferred from
the 2026-04-27 audit (`docs/reports/optimization-audit-2026-04-27.md`). The
audit completed three things in-tree: the `cmaes_cov` -> `cmaes` /
`ga_elite` -> `ga` rename, the `manufacturing_cost` fitness term, and the
`noise_quality_preset` categorical gene with a 3-tier cost table.

Everything below is **deferred work**. Read the audit report first, then the
prompt(s) you are about to execute, then the listed source files.

## Mission Invariants (CLAUDE.md)

- Realism > determinism > performance > convenience.
- No `except Exception:` in new code.
- No back-compat shims (the algorithm-token migration is the one exception
  and it is read-only).
- No source file >1,000 lines.
- Use `log_event()`, never `print()`.
- Do NOT modify `optimization/gpu/` files unless the user explicitly says so.

## Subsystem Map

| Surface | Path |
|---|---|
| CMA-ES + GA breeding | `src/robot_grasp/optimization/core/engine.py` |
| Genome encode/decode, history | `src/robot_grasp/optimization/core/evolution.py` |
| Fitness aggregation | `src/robot_grasp/optimization/core/fitness.py` |
| Defaults, weights, algorithm tokens | `src/robot_grasp/optimization/core/defaults.py` |
| Variable registry | `src/robot_grasp/optimization/variables/registry.py` |
| Sensor + noise costs | `src/robot_grasp/robotics/sensing/costs.py` |
| Orchestration | `src/robot_grasp/ui/dashboard/analysis/orchestration.py` |
| Headless runner | `src/robot_grasp/ui/dashboard/analysis/headless.py` |
| UI optimisation mixin | `src/robot_grasp/ui/dashboard/analysis/optimization.py` |
| UI layout | `src/robot_grasp/ui/dashboard/interaction/layout.py` |
| Persistence | `src/robot_grasp/ui/runtime/shared/persistence.py` |
| Tests | `src/tests/test_optimization_*.py`, `src/tests/test_noise_quality_presets.py` |

## What the audit established (do not redo)

- Genome: ordered `np.float64` vector for continuous + integer-relaxed genes;
  categoricals (sensor_group, family, controller_type, noise_quality_preset,
  controller_input_filter_method, tip_material_profile) are dict-only and
  mutate by independent Bernoulli flips.
- CMA-ES: rank-μ with EMA mean and covariance, PSD projection via
  eigendecomposition, multivariate-normal sampling. Hand-rolled in
  `cmaes_next_population` (~150 lines).
- GA path: elite selection + categorical mutation, NOT a real (μ, λ)-GA.
- 7 sensor families (ideal, P1, R1, H1, D1, N1, A2) with cost figures
  attached, 3 noise presets (low/medium/high) with costs.
- Fitness has 8 weights. `manufacturing_cost` is opt-in (default 0.0).

## Verification gates each prompt must satisfy

1. Targeted tests for the change pass.
2. `pytest -k "optim or cmaes or evolution or fitness or cross_validation"` stays green.
3. Governance suite stays green.
4. No new file > 1,000 lines.
5. Headless smoke run on the example config completes without raising.

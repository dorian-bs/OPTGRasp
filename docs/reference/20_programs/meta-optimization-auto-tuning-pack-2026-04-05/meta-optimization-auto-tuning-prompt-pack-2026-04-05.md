---
type: program-pack
status: active
created: 2026-04-05
updated: 2026-04-05
tags: [optimization, meta-optimization, hyperparameter-tuning, bayesian, cma-es, auto-tuning]
scope: optimization-pipeline
---

# Meta-Optimization: Automatic Evolution Strategy Hyperparameter Tuning — Prompt Pack 2026-04-05

## Goal

Implement an automated meta-optimization system that discovers optimal evolution
strategy hyperparameters for each robot configuration without manual tuning.
The system must produce robot-specific optimizer presets that maximize convergence
speed and solution quality for the inner-loop evolution strategy (CMA-ES / GA-Elite).

**Product intent**: Any user loading a new robot XML should be able to run a single
command that produces a tuned optimizer configuration — eliminating the current
trial-and-error workflow of manually adjusting population size, CMA step scale,
learning rates, elite fractions, mutation rates, and fitness weights for each
gripper/sensor/task combination.

## Problem Statement

### Current State

The OPT evolution strategy has **27+ hyperparameters** that control search behavior:

| Category | Parameters | Current Defaults |
|----------|-----------|------------------|
| **Population** | `pop_size`, `elite_count`, `generations` | 8, 2, 40 |
| **CMA-ES** | `step_scale`, `mean_lr`, `cov_lr`, `elite_frac`, `cov_reg`, `category_mutation_prob` | 0.35, 0.60, 0.30, 0.35, 1e-5, 0.20 |
| **GA-Elite** | `mutation_std_ratio` | 0.15 |
| **Fitness Weights** | `error`, `ideal_input`, `overshoot`, `stability`, `effort`, `compute`, `noise_quality` | 1.0, 0.35, 0.60, 0.20, 0.05, 0.0, 0.15 |
| **Evaluation** | `eval_duration_s`, `runtime_speed_scale`, `fidelity_profile` | 2.0, 1.0, faithful |
| **Search Space** | material bounds, controller gene selection | wide defaults |

These defaults work reasonably across robots but are not optimal for any specific
configuration. Different robots have fundamentally different dynamics:

- A compliant 2-finger pincer with soft tips needs different CMA exploration than
  a rigid Robotiq 2F-85 with hard contacts.
- High-DOF grippers need larger populations for sufficient coverage.
- Tasks with fast force transients need different fitness weight emphasis than
  steady-state holding tasks.

### Why This Matters for Sim-to-Real

Suboptimal optimizer hyperparameters waste compute budget on poor exploration
strategies and converge to inferior solutions. For sim-to-real transfer, the
optimized controller/material parameters directly determine real-robot grasp
performance. Finding the best possible solution — not just an acceptable one — is
the difference between a reliable grasp policy and one that drops objects.

## Architectural Decision: Two-Layer Bayesian Meta-Optimization

### Approach Selection Rationale

| Approach | Pros | Cons | Verdict |
|----------|------|------|---------|
| **Grid Search** | Simple, parallel | Curse of dimensionality with 10+ meta-params | Rejected |
| **Random Search** | Better coverage than grid | No learning from past evaluations | Rejected |
| **Population-Based Training (PBT)** | Online adaptation during training | Requires concurrent population — wasteful for small pop_size | Rejected |
| **Full CMA-ES on CMA-ES** | Self-referential elegance | Too many meta-evaluations; each is a full optimization run | Rejected |
| **Bayesian Optimization (BO)** | Sample-efficient; models HP→performance surface; handles noise | Needs careful surrogate design; sequential | **Selected** |
| **Bayesian + Warm-Start Transfer** | BO + cross-robot prior transfer | Extra complexity but high value for multi-robot fleet | **Selected (Phase 2)** |

### Why Bayesian Optimization

1. **Sample efficiency**: Each meta-evaluation requires running a full inner-loop
   optimization (40 generations × 8 candidates × 2s each = ~10 min minimum).
   BO typically needs 30-80 evaluations vs 500+ for random/evolutionary search.
2. **Noisy black-box**: The inner optimization fitness is stochastic (different
   random seeds, contact dynamics variance). BO with Gaussian Process surrogates
   naturally handles observation noise.
3. **Mixed parameter types**: BO frameworks (Optuna, SMAC) natively handle
   continuous, integer, categorical, and conditional hyperparameters.
4. **Transfer learning**: GP priors from one robot can warm-start tuning for
   similar robots, amortizing the meta-optimization cost across a fleet.
5. **Proven at scale**: SMAC (Sequential Model-based Algorithm Configuration)
   and Optuna are the standard tools for algorithm configuration in the
   optimization community (López-Ibáñez et al. 2016, Akiba et al. 2019).

### System Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   Meta-Optimizer (Outer Loop)            │
│                                                         │
│  Bayesian Optimization (Optuna/TPE)                     │
│  ┌───────────────────────────────────────────────┐      │
│  │ Trial N: {pop=12, step_scale=0.28, ...}       │      │
│  │          ↓                                    │      │
│  │  ┌─────────────────────────────────────┐      │      │
│  │  │  Inner Optimization (Existing ES)   │      │      │
│  │  │  - HeadlessOptimizationSession      │      │      │
│  │  │  - 40 gen × 12 pop × 3 seeds        │      │      │
│  │  │  → best_fitness, convergence_rate,  │      │      │
│  │  │    final_variance, wall_time         │      │      │
│  │  └─────────────────────────────────────┘      │      │
│  │          ↓                                    │      │
│  │  meta_score = f(best_fitness,                 │      │
│  │                 convergence_speed,             │      │
│  │                 robustness_across_seeds)       │      │
│  └───────────────────────────────────────────────┘      │
│                                                         │
│  Surrogate: Tree-structured Parzen Estimator (TPE)      │
│  Pruner: Hyperband (early-stop poor HP configs)          │
│  Storage: SQLite (resume-safe, inspectable)              │
│                                                         │
│  Output: robot_config_optimized_hparams.json             │
└─────────────────────────────────────────────────────────┘
```

## Execution Order

Execute prompts sequentially. Each prompt depends on the previous one.

| Order | Prompt | Priority | Title | Key Deliverable |
|-------|--------|----------|-------|-----------------|
| 1 | [1A](prompt-1a-meta-objective-and-inner-loop-harness.prompt.md) | P0 | Meta-Objective + Inner-Loop Harness | Deterministic inner-loop wrapper with multi-seed aggregation |
| 2 | [2A](prompt-2a-bayesian-meta-optimizer-core.prompt.md) | P0 | Bayesian Meta-Optimizer Core | Optuna-based outer loop with TPE + Hyperband |
| 3 | [3A](prompt-3a-meta-search-space-and-constraints.prompt.md) | P0 | Meta Search Space + Constraint System | Structured HP space with robot-aware conditionals |
| 4 | [4A](prompt-4a-convergence-analysis-and-meta-scoring.prompt.md) | P1 | Convergence Analysis + Meta-Scoring | Multi-objective meta-fitness with convergence diagnostics |
| 5 | [5A](prompt-5a-warm-start-transfer-and-robot-profiles.prompt.md) | P1 | Warm-Start Transfer + Robot Profiles | Cross-robot prior transfer + profile database |
| 6 | [6A](prompt-6a-cli-runner-and-result-export.prompt.md) | P1 | CLI Runner + Result Export + Validation | End-to-end CLI, JSON export, integration tests |

## Shared Context

All prompts must read [shared-context.md](shared-context.md) before starting.

## Key Modules Touched

- `src/robot_grasp/optimization/meta/` — **NEW**: entire meta-optimization subsystem
- `src/robot_grasp/optimization/core/evolution.py` — minor: expose convergence metrics
- `src/robot_grasp/optimization/fitness_accumulator.py` — minor: structured summary export
- `src/robot_grasp/optimization/headless_runner.py` — minor: programmatic API for meta-caller
- `src/robot_grasp/ui/runtime/shared/defaults.py` — minor: meta-optimization defaults
- `run/optimization/run_meta_optimization.py` — **NEW**: CLI entrypoint
- `run/optimization/run_headless_optimization.py` — minor: return structured result

## Dependencies

- `optuna>=3.5` — Bayesian optimization framework (TPE, Hyperband, SQLite storage)
- No other new external dependencies required.

## Intentional Behavior Changes

None. This system is additive — it wraps the existing optimization pipeline
without modifying inner-loop behavior. The inner optimization runs identically
to the current headless runner.

## Validation Strategy

Each prompt includes focused validation. Prompt 6A is the final gate with:
- Deterministic reproducibility tests (same meta-seed → same HP recommendations)
- Inner-loop fitness equivalence (meta-wrapper produces identical fitness to direct headless run)
- Cross-robot profile generation test (2+ XMLs produce distinct HP recommendations)
- Wall-time regression check (meta-overhead < 5% of inner-loop time)

## References

- Bergstra et al. (2011) "Algorithms for Hyper-Parameter Optimization" — TPE foundation
- Akiba et al. (2019) "Optuna: A Next-generation Hyperparameter Optimization Framework"
- Li et al. (2018) "Hyperband: A Novel Bandit-Based Approach to Hyperparameter Optimization"
- Hutter et al. (2011) "Sequential Model-Based Optimization for General Algorithm Configuration" (SMAC)
- Hansen (2016) "The CMA Evolution Strategy: A Tutorial" — CMA-ES self-adaptation theory
- López-Ibáñez et al. (2016) "The irace package: Iterated Racing for Automatic Algorithm Configuration"

---
type: program-pack
status: active
created: 2026-04-05
updated: 2026-04-05
tags: [optimization, throughput, performance, mpc, caching, evaluation]
scope: optimization-pipeline
---

# Optimization Throughput Overhaul — Prompt Pack 2026-04-05

## Goal

Maximize optimization candidate evaluation throughput while preserving force-control
realism and deterministic fitness ranking. Target: >2x total optimization speed
through systematic elimination of bottlenecks identified in the
[optimization throughput audit](../../30_reviews/runtime-execution-performance/optimization-throughput-audit-2026-04-05.md).

## Execution Order

Execute prompts sequentially. Each prompt builds on infrastructure from previous ones.
Prompts 1A-2A are P0 (highest impact, no dependencies on each other — can be parallelized).
Prompts 3A-5A are P1 (high impact, depend on 2A for snapshot API).
Prompt 6A is P2 (medium impact, depends on 5A fast-path). Prompt 7A is final validation.

| Order | Prompt | Priority | Title | Key Metric |
|-------|--------|----------|-------|------------|
| 1 | [1A](prompt-1a-mpc-solver-replacement.prompt.md) | P0 | MPC Solver: IPOPT → QP | 10-50x per-solve speedup |
| 2 | [2A](prompt-2a-lock-consolidation-state-snapshot.prompt.md) | P0 | Lock Consolidation + State Snapshot | 13→1 lock ops/iteration |
| 3 | [3A](prompt-3a-evaluation-architecture-refactor.prompt.md) | P1 | Evaluation: Polling → Event-Driven | ~8s/gen sleep eliminated |
| 4 | [4A](prompt-4a-xml-and-sensor-caching.prompt.md) | P1 | XML + Sensor Processor Caching | ~1.3s/gen reset waste eliminated |
| 5 | [5A](prompt-5a-observation-fast-path.prompt.md) | P1 | Observation Fast-Path + Contact Opt | 15-30% loop cycle reduction |
| 6 | [6A](prompt-6a-fidelity-warmup-optimization.prompt.md) | P2 | Fidelity Profile + Warmup Fast-Forward | 10-25% throughput improvement |
| 7 | [7A](prompt-7a-validation-and-profiling.prompt.md) | — | Validation + Profiling + Documentation | Regression gate |

## Shared Context

All prompts must read [shared-context.md](shared-context.md) before starting.

## Source Review

This pack implements findings from:
- [Optimization Throughput Audit 2026-04-05](../../30_reviews/runtime-execution-performance/optimization-throughput-audit-2026-04-05.md)
- [Runtime Execution Performance Review 2026-04-03](../../30_reviews/runtime-execution-performance/runtime-execution-performance-review-2026-04-03.md)

## Intentional Behavior Changes

This pack explicitly permits these behavior changes when justified:

1. **MPC stiffness linearization** (1A): Reference-based stiffness replaces state-dependent
   stiffness in MPC dynamics. Already used for feedforward term. Low impact on tracking.
2. **Noise-lite mode** (6A): Single white-noise component during optimization instead of
   4-component noise model. Fitness ranking is noise-robust.
3. **Warmup fast-forward** (6A): Physics-only warmup replaces wall-time sleep. Same
   settling physics, no controller output during warmup.

## Key Modules Touched

- `src/robot_grasp/robotics/control/mpc.py` — solver swap, graph caching
- `src/robot_grasp/ui/runtime/physics/thread.py` — snapshot, warmup, debug dict
- `src/robot_grasp/ui/runtime/physics/mixins/` — loop, sensor, control_lifecycle, env
- `src/robot_grasp/ui/runtime/shared/state.py` — snapshot API, headless lock
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` — evaluation architecture
- `src/robot_grasp/simulator/pinch_task.py` — contact optimization, model caching
- `src/robot_grasp/config/xml/builder.py` — XML caching
- `src/robot_grasp/robotics/sensing/factory.py` — sensor processor caching

## Validation Strategy

Each prompt includes focused validation commands. Prompt 7A is the final gate
running full regression + profiling comparison + fitness ranking equivalence.

Minimum test commands (from AGENTS.md):
```bash
# Control/runtime safety
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q

# UI/shared-state
python -m pytest src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q
```

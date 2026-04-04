---
type: review
scope: codebase
status: snapshot
review_date: 2026-04-04
updated: 2026-04-04
tags: [quality, architecture, maintainability, realism, determinism]
---

# Codebase Quality Review (2026-04-04)

Related:

- [Reference Home](../../00_home/opt-local-brain-home.md)
- [Codebase Quality Review (2026-03-22)](./codebase-quality-review-2026-03-22.md)
- [Runtime Execution Performance Review (2026-04-03)](../runtime-execution-performance/runtime-execution-performance-review-2026-04-03.md)
- [Runtime Execution Performance Deep Dive (2026-04-03)](../runtime-execution-performance/runtime-execution-performance-deep-dive-2026-04-03.md)
- [Simulator Architecture](../../../simulator-usage/simulator-architecture.md)
- [Control Modeling](../../../simulator-usage/control-modeling.md)
- [Sensor Modeling](../../../simulator-usage/sensor-modeling.md)
- [Optimization and Validation](../../../simulator-usage/optimization-and-validation.md)
- [Paper Summary Hardman 2025](../../../simulator-usage/paper-summary-hardman-2025.md)

## Scope

This review evaluates:

1. Current implementation quality against intended program use.
2. What is correctly implemented and protecting realism and determinism.
3. What should be improved next for reliability, observability, and maintainability.
4. An intended-use-aligned exploration strategy for future implementation.

## Intended Use Lens

From repository documentation, OPT is intended to be:

1. A realism-first tactile grasp simulator for sim-to-real transfer.
2. A reproducible platform for morphology, sensing, and control co-design.
3. A production workflow surface for interactive runtime tuning, headless optimization, and model validation.

This means quality decisions should prioritize:

1. Physical and control realism.
2. Deterministic and reproducible behavior.
3. Explicit fallback and observability contracts.
4. Maintainability of high-risk runtime and optimization surfaces.

## Evidence Snapshot (2026-04-04)

1. Full regression suite status: 291 passed.
2. Focused control and runtime bundle status: 41 passed.
3. Focused UI and shared-state bundle status: 27 passed.
4. Static architecture snapshot from code map index: 60 modules, 133 directed edges, 4 modules in cycles.
5. Size concentration remains high in orchestration-heavy files:
   - [src/robot_grasp/ui/dashboard/analysis/optimization.py](../../../../src/robot_grasp/ui/dashboard/analysis/optimization.py)
   - [src/robot_grasp/ui/dashboard/interaction/controls.py](../../../../src/robot_grasp/ui/dashboard/interaction/controls.py)
   - [src/robot_grasp/ui/dashboard/interaction/layout.py](../../../../src/robot_grasp/ui/dashboard/interaction/layout.py)
   - [src/robot_grasp/ui/runtime/shared/state.py](../../../../src/robot_grasp/ui/runtime/shared/state.py)
6. Observability risk signal remains: many broad exception paths and pass fallbacks in runtime-adjacent code.
7. Determinism risk signal remains: runtime noise and UI optimization randomness use unseeded RNG constructors.

## What Is Correctly Implemented

### 1. Architecture contract is clear and coherent

The system has a stable two-loop topology with an explicit cross-thread state contract and no intentional UI to physics bypass paths.

Evidence:

- [docs/simulator-usage/simulator-architecture.md](../../../simulator-usage/simulator-architecture.md)
- [src/robot_grasp/ui/runtime/shared/state.py](../../../../src/robot_grasp/ui/runtime/shared/state.py)
- [src/robot_grasp/ui/runtime/physics/thread.py](../../../../src/robot_grasp/ui/runtime/physics/thread.py)

### 2. Runtime pipeline structure supports both fidelity and throughput work

Control-step quantization, scenario synchronization, queue-based telemetry transfer, and profiling surfaces are implemented and documented.

Evidence:

- [docs/simulator-usage/simulator-architecture.md](../../../simulator-usage/simulator-architecture.md)
- [docs/simulator-usage/optimization-and-validation.md](../../../simulator-usage/optimization-and-validation.md)
- [run/architecture/profile_runtime_pipeline.py](../../../../run/architecture/profile_runtime_pipeline.py)

### 3. Control modeling guardrails are explicit and test-backed

PID and MPC behaviors, filter methods, and lifecycle refresh behavior are documented and covered by dedicated tests.

Evidence:

- [docs/simulator-usage/control-modeling.md](../../../simulator-usage/control-modeling.md)
- [src/tests/test_pid_controller.py](../../../../src/tests/test_pid_controller.py)
- [src/tests/test_mpc_controller.py](../../../../src/tests/test_mpc_controller.py)
- [src/tests/test_controller_lifecycle_mpc_horizon_refresh.py](../../../../src/tests/test_controller_lifecycle_mpc_horizon_refresh.py)

### 4. Sensor family routing and fallback semantics are explicit

Family routing, strict-mode behavior, and fallback strategy are implemented as first-class contracts, including modeled families.

Evidence:

- [docs/simulator-usage/sensor-modeling.md](../../../simulator-usage/sensor-modeling.md)
- [src/robot_grasp/robotics/sensing/factory.py](../../../../src/robot_grasp/robotics/sensing/factory.py)
- [src/tests/test_sensor_physics_models.py](../../../../src/tests/test_sensor_physics_models.py)

### 5. Governance and quality surfaces are mature

The repository has clear contracts for collaboration, observability, architecture mapping, and targeted validation routing.

Evidence:

- [AGENTS.md](../../../../AGENTS.md)
- [docs/simulator-usage/collaboration-playbook.md](../../../simulator-usage/collaboration-playbook.md)
- [docs/reference/10_domains/architecture/runtime-observability-contract.md](../../10_domains/architecture/runtime-observability-contract.md)
- [docs/reference/60_code-map/app-development-code-map.md](../../60_code-map/app-development-code-map.md)

## What Can Be Improved (Priority Order)

### P0 Reliability and determinism fixes

1. Harden controller profile loading against malformed JSON.
   - Current behavior can raise JSON decode exceptions from profile load.
   - Target files:
     - [src/robot_grasp/ui/runtime/shared/state.py](../../../../src/robot_grasp/ui/runtime/shared/state.py)
   - [src/robot_grasp/ui/dashboard/analysis/persistence.py](../../../../src/robot_grasp/ui/dashboard/analysis/persistence.py)

2. Enforce canonical controller type validation during profile load.
   - Current behavior accepts invalid controller type payload values.
   - This can desynchronize branch choices between shared-state active filter mapping and controller object instantiation.
   - Target files:
     - [src/robot_grasp/ui/runtime/shared/state.py](../../../../src/robot_grasp/ui/runtime/shared/state.py)
     - [src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py](../../../../src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py)

3. Eliminate silent startup fallback on profile-load errors.
   - Broad exception swallowing should become explicit runtime events.
   - Target files:
     - [src/robot_grasp/ui/runtime/app.py](../../../../src/robot_grasp/ui/runtime/app.py)
     - [src/robot_grasp/optimization/headless_runner.py](../../../../src/robot_grasp/optimization/headless_runner.py)

4. Add deterministic seed plumbing for runtime noise and optimization randomness.
   - Current constructors are unseeded in key paths.
   - Target files:
     - [src/robot_grasp/ui/runtime/physics/thread.py](../../../../src/robot_grasp/ui/runtime/physics/thread.py)
     - [src/robot_grasp/ui/dashboard/analysis/optimization.py](../../../../src/robot_grasp/ui/dashboard/analysis/optimization.py)

### P1 Observability and test-gap closure

1. Replace broad exception pass blocks in runtime-critical paths with rate-limited structured events.
2. Add explicit regression tests for:
   - corrupt profile load behavior
   - invalid controller type payload handling
   - startup and headless fallback observability
3. Add deterministic replay tests for fixed seeds in optimization and noise-enabled runtime.

Target tests:

- [src/tests/test_shared_state_controller_io.py](../../../../src/tests/test_shared_state_controller_io.py)
- [src/tests/test_optimization_scenario_sampling.py](../../../../src/tests/test_optimization_scenario_sampling.py)
- [src/tests/test_runtime_sample_queue.py](../../../../src/tests/test_runtime_sample_queue.py)

### P1 Maintainability risk reduction

1. Continue decomposition of orchestration-heavy modules, especially optimization UI analysis and shared-state persistence logic.
2. Introduce clearer seam objects for config validation and schema migration.
3. Keep high-fan-out runtime modules small and interface-driven.

### P2 Sim-to-real contract hardening

1. Convert roadmap-level sensor calibration goals into explicit acceptance thresholds by family and benchmark axis.
2. Expand family-specific realism acceptance tests aligned with documented benchmark behavior from Hardman 2025.
3. Add repeatable model-validation gates tied to artifact version and dataset provenance.

## Educated Exploration Strategy (Documentation-Aligned)

This strategy is designed for the intended objective: task-optimized sensor selection with deterministic and realistic control behavior.

### Phase A: Reproducible baseline harness

Objective:

- Ensure every exploration run is reproducible and diagnosable.

Actions:

1. Add one global experiment seed contract in shared defaults and optimization payloads.
2. Route seed into runtime noise generator and optimization RNG constructors.
3. Persist seed and run id in all result and progress artifacts.

Success criteria:

1. Two runs with identical seed and config produce equivalent optimization trajectories within tolerance.
2. Diagnostics include seed, scenario, XML, controller mode, and runtime profile.

### Phase B: Sensor realism characterization loops

Objective:

- Improve fidelity of modeled families under documented benchmark axes.

Actions:

1. Build family-level acceptance sheets for force, human-touch sensitivity, and localization behavior.
2. Add scenario bundles that emulate normal, inward, and outward loading patterns.
3. Couple calibration artifacts to test fixtures and enforce version checks.

Success criteria:

1. Family models meet explicit threshold bands per benchmark axis.
2. Fallback rate is visible and bounded in strict and non-strict modes.

### Phase C: Control robustness under varied sensor families

Objective:

- Ensure PID and MPC remain stable and bounded across family-dependent noise and dynamics.

Actions:

1. Expand cross-product tests across controller type, filter method, and sensor family.
2. Track overshoot, settling time, and mode-switch chatter under fixed seeds.
3. Add fail-fast assertions for unbounded observer or filter states.

Success criteria:

1. Bounded control outputs for all validated combinations.
2. Stable mode-switch behavior with low chatter across target scenarios.

### Phase D: Optimization quality and throughput co-design

Objective:

- Balance runtime throughput gains with retained physical plausibility.

Actions:

1. Use runtime pipeline and rate-horizon-speed profilers as mandatory pre and post checks for optimization runtime refactors.
2. Keep fidelity profiles explicit and tied to evaluation context.
3. Add result replay validation from stored bundles as a quality gate.

Success criteria:

1. Throughput and quality metrics move in expected direction without hidden realism regressions.
2. Stored optimization bundles are replayable with consistent ranking.

## Future Implementation Advice

### Near term (next 2 sprints)

1. Close P0 reliability issues first.
2. Add deterministic seed contract and replay checks.
3. Convert silent exception paths in startup and headless execution into explicit structured events.

### Mid term (next 1 to 2 months)

1. Split optimization analysis orchestration into smaller domain modules.
2. Introduce schema-validation helpers for profile and preference payloads.
3. Add long-run stress and UI burst tests aligned with documented current gaps.

### Longer term

1. Build family-level realism scorecards tied to benchmark evidence.
2. Promote throughput and realism SLOs into CI-tracked quality indicators.
3. Add trend tracking for architecture hotspot concentration and cycle reintroduction.

## Recommended Quality Gate Additions

1. Corrupt profile load gate:
   - malformed profile must not crash runtime flow.
   - structured event must be emitted.

2. Invalid controller type gate:
   - non-canonical values must normalize to default.
   - control instantiation and active filter mapping must remain consistent.

3. Deterministic replay gate:
   - fixed seed optimization run must produce stable summary metrics.

4. Long-run runtime gate:
   - sustained run with UI updates must preserve queue health, bounded lag, and no unbounded drop growth.

## Verdict

The codebase is strong on documented architecture, control and sensor contracts, and baseline regression health. The highest-value next work is to harden reliability and determinism at persistence and startup boundaries, then reinforce observability and module decomposition so future sim-to-real expansion remains safe and maintainable.

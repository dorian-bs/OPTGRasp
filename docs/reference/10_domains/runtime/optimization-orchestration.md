---
type: reference
domain: runtime
status: active
updated: 2026-04-05
tags: [runtime, optimization, headless, profiling, reproducibility]
---

# Optimization Orchestration

## Related

- [Domain References](../domains-index.md)
- [Optimization and Validation](../../../simulator-usage/optimization-and-validation.md)
- [Physics Loop Determinism](./physics-loop-determinism.md)
- [Shared State and Persistence](./shared-state-persistence.md)

## Why This Note Exists

The optimization subsystem reuses runtime control and sensing behavior for search and profiling without treating optimization as a separate simulator. This is why optimization changes often affect runtime fidelity, shared-state behavior, and progress reporting at the same time.

This note covers the orchestration layer, not the mathematical details of every objective or search algorithm.

## Primary Modules

- `robot_grasp.optimization.headless_runner`
- `robot_grasp.optimization.core.evolution`
- `robot_grasp.optimization.variables.registry`
- `run/optimization/run_headless_optimization.py`
- `run/architecture/profile_runtime_pipeline.py`
- `run/architecture/profile_parallel_optimization.py`

## Core Flow

### 1. Discover optimization targets

`discover_optimizable_xmls()` scans the asset tree and excludes XML families that are intentionally not part of the optimization target set.

### 2. Reuse one headless runtime session

`run_headless_optimization_batch()` starts one `SharedState` and one `PhysicsThread`, then reuses them across XML runs.

Per XML, the orchestration layer:

- updates the active XML
- sets the default scenario for that XML
- infers lift bounds
- triggers a reset cycle
- waits until reset completion before evaluation continues

### 3. Reuse UI optimization logic without the UI renderer

`HeadlessOptimizationSession` inherits the UI optimization/control mixins so headless runs stay aligned with the UI-facing optimization path instead of drifting into a separate logic branch.

### 4. Emit stable progress and result artifacts

Headless optimization writes:

- per-generation progress snapshots
- best-fitness histories
- saved result names
- status payloads

Progress writes are intentionally atomic through temporary-file replacement.

### 5. Profile runtime behavior

The architecture profiling scripts use the same runtime surfaces to measure:

- loop-stage time shares
- effective sim-seconds per wall-second
- controller cadence quality
- UI coupling overhead
- parallel optimization cost

## Usage and Extension Guidance

### Add a new optimization variable

Put bounded search-space and normalization behavior in the optimization registry/evolution layer, not in the headless runner.

### Add a new runtime-facing optimization preference

Keep the same contract across:

- shared defaults
- shared-state persistence
- UI control surfaces
- headless optimization config loading

### Change progress payload shape

Treat progress JSON as an automation contract. If the shape changes, document it and update all readers in the same change.

## Guardrails

- Preserve reset-cycle synchronization between XML evaluations.
- Keep headless behavior aligned with the UI optimization path rather than inventing a parallel implementation.
- Keep progress payloads and saved-result naming stable for automation consumers.
- Preserve deterministic candidate clipping and normalization semantics.
- Keep optimization-time controller acceleration bounded by explicit runtime fidelity rules.

## Primary Tests

- `src/tests/test_optimization_runtime_speed_scale.py`
- `src/tests/test_optimization_parallel_worker_runtime.py`
- `src/tests/test_optimization_evolution_plot_data.py`
- `src/tests/test_optimization_evolution_moving_average.py`
- `src/tests/test_optimization_scale_normalization.py`
- `src/tests/test_optimization_fitness_components.py`
- `src/tests/test_optimization_scenario_sampling.py`
- `src/tests/test_optimization_family_selector.py`
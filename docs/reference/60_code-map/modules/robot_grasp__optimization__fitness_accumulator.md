---
type: code-map-module
module: robot_grasp.optimization.fitness_accumulator
source_path: src/robot_grasp/optimization/fitness_accumulator.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.008333
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: medium
---

# robot_grasp.optimization.fitness_accumulator

- Source file: `src/robot_grasp/optimization/fitness_accumulator.py`
- In degree: 1
- Out degree: 0
- Hotspot score: 0.008333
- Instability: 0.000000

## Module Intent

- Role: Search and evaluation orchestration
- Why this module exists: Runs optimization loops and candidate evaluation under runtime fidelity constraints.
- Sim-to-real impact: high
- Change risk: medium
- Intent source: namespace (robot_grasp.optimization.*)

### LLM Guardrails

- Preserve optimization preference schema compatibility.
- Keep worker-thread safety invariants for UI and headless execution.

### Primary Tests

- src/tests/test_optimization_runtime_speed_scale.py
- src/tests/test_optimization_evolution_plot_data.py

## Imports

- None

## Imported By

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 2; imports 1; calls 1; symbols: FitnessAccumulator)

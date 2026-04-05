---
type: code-map-module
module: robot_grasp.optimization.variables.registry
source_path: src/robot_grasp/optimization/variables/registry.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.081667
instability: 0.200000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: medium
---

# robot_grasp.optimization.variables.registry

- Source file: `src/robot_grasp/optimization/variables/registry.py`
- In degree: 4
- Out degree: 1
- Hotspot score: 0.081667
- Instability: 0.200000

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 3; imports 1; calls 2; symbols: canonical_input_filter_method)

## Imported By

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 12; imports 7; calls 5; symbols: controller_default_fixed_values;controller_gene_items;normalize_controller_fixed_defaults)
- [robot_grasp.optimization.core.evolution](robot_grasp__optimization__core__evolution.md) (weight 4; imports 3; calls 1; symbols: controller_gene_search_bounds)

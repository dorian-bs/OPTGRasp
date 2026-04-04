---
type: code-map-module
module: robot_grasp.optimization.core.evolution
source_path: src/robot_grasp/optimization/core/evolution.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.183246
instability: 0.571429
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: medium
---

# robot_grasp.optimization.core.evolution

- Source file: `src/robot_grasp/optimization/core/evolution.py`
- In degree: 3
- Out degree: 4
- Hotspot score: 0.183246
- Instability: 0.571429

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

- [robot_grasp.optimization.variables.registry](robot_grasp__optimization__variables__registry.md) (weight 4; imports 3; calls 1; symbols: controller_gene_search_bounds)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;optimization_preferences_defaults)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 2; imports 0; calls 2; symbols: canonical_tip_body_type;canonical_tip_material_profile)

## Imported By

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 22; imports 11; calls 11; symbols: clip_range;sample_uniform;normalize_to_unit;candidate_category_value;build_optimization_evolution_spec;record_optimization_individual_evolution;clip_candidate;continuous_gene_specs)

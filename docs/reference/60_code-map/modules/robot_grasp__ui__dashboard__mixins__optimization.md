---
type: code-map-module
module: robot_grasp.ui.dashboard.mixins.optimization
source_path: src/robot_grasp/ui/dashboard/mixins/optimization.py
generated_at: 2026-04-02T16:04:07.378771+00:00
hotspot_score: 0.334425
instability: 0.800000
in_cycle: 0
---

# robot_grasp.ui.dashboard.mixins.optimization

- Source file: `src/robot_grasp/ui/dashboard/mixins/optimization.py`
- In degree: 2
- Out degree: 8
- Hotspot score: 0.334425
- Instability: 0.800000

## Imports

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 26; imports 1; calls 25; symbols: canonical_input_filter_method;canonical_object_material_preset;object_material_continuous_from_preset;object_material_params_from_continuous)
- [robot_grasp.optimization.core.evolution](robot_grasp__optimization__core__evolution.md) (weight 22; imports 11; calls 11; symbols: clip_range;sample_uniform;normalize_to_unit;candidate_category_value;build_optimization_evolution_spec;record_optimization_individual_evolution;clip_candidate;continuous_gene_specs)
- [robot_grasp.optimization.variables.registry](robot_grasp__optimization__variables__registry.md) (weight 12; imports 7; calls 5; symbols: controller_default_fixed_values;controller_gene_items;normalize_controller_fixed_defaults)
- [robot_grasp.ui.dashboard.helpers.normalization](robot_grasp__ui__dashboard__helpers__normalization.md) (weight 11; imports 3; calls 8; symbols: clamp_int;normalize_range_pair;clamp_float)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 10; imports 0; calls 10; symbols: canonical_tip_material_profile;canonical_tip_body_type)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

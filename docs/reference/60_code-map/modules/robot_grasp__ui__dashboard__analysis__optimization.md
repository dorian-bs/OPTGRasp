---
type: code-map-module
module: robot_grasp.ui.dashboard.analysis.optimization
source_path: src/robot_grasp/ui/dashboard/analysis/optimization.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.725970
instability: 0.842105
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.analysis.optimization

- Source file: `src/robot_grasp/ui/dashboard/analysis/optimization.py`
- In degree: 3
- Out degree: 16
- Hotspot score: 0.725970
- Instability: 0.842105

## Module Intent

- Role: Interactive tuning and visualization surface
- Why this module exists: Provides human-in-the-loop controls, persistence actions, and telemetry visualization.
- Sim-to-real impact: supporting
- Change risk: medium
- Intent source: namespace (robot_grasp.ui.dashboard.*)

### LLM Guardrails

- Do not call DearPyGui item APIs from worker threads.
- Preserve UI-to-shared-state write semantics and naming contracts.

### Primary Tests

- src/tests/test_dashboard_helpers.py
- src/tests/test_dashboard_mixin_characterization.py

## Imports

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 38; imports 1; calls 37; symbols: canonical_input_filter_method;canonical_object_material_preset;canonical_optimization_fidelity_profile;object_material_continuous_from_preset;optimization_preferences_defaults;object_material_params_from_continuous)
- [robot_grasp.optimization.core.evolution](robot_grasp__optimization__core__evolution.md) (weight 22; imports 11; calls 11; symbols: clip_range;sample_uniform;normalize_to_unit;candidate_category_value;build_optimization_evolution_spec;record_optimization_individual_evolution;clip_candidate;continuous_gene_specs)
- [robot_grasp.ui.dashboard.helpers.normalization](robot_grasp__ui__dashboard__helpers__normalization.md) (weight 13; imports 3; calls 10; symbols: clamp_int;normalize_range_pair;clamp_float)
- [robot_grasp.optimization.variables.registry](robot_grasp__optimization__variables__registry.md) (weight 12; imports 7; calls 5; symbols: controller_default_fixed_values;controller_gene_items;normalize_controller_fixed_defaults)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 10; imports 0; calls 10; symbols: canonical_tip_material_profile;canonical_tip_body_type)
- [robot_grasp.config.xml.builder](robot_grasp__config__xml__builder.md) (weight 4; imports 2; calls 2; symbols: clear_xml_cache)
- [robot_grasp.simulator.pinch_task](robot_grasp__simulator__pinch_task.md) (weight 4; imports 2; calls 2; symbols: clear_model_cache)
- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 3; imports 1; calls 2; symbols: log_event)
- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [robot_grasp.optimization.fitness_accumulator](robot_grasp__optimization__fitness_accumulator.md) (weight 2; imports 1; calls 1; symbols: FitnessAccumulator)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

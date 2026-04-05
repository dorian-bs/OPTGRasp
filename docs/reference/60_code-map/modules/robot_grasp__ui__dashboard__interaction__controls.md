---
type: code-map-module
module: robot_grasp.ui.dashboard.interaction.controls
source_path: src/robot_grasp/ui/dashboard/interaction/controls.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.500083
instability: 0.750000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.interaction.controls

- Source file: `src/robot_grasp/ui/dashboard/interaction/controls.py`
- In degree: 4
- Out degree: 12
- Hotspot score: 0.500083
- Instability: 0.750000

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 23; imports 1; calls 22; symbols: canonical_input_filter_method;canonical_force_command_mode;mpc_q_to_log10;mpc_r_to_log10;mpc_q_from_log10;mpc_r_from_log10;canonical_object_material_preset;canonical_optimization_fidelity_profile)
- [robot_grasp.ui.dashboard.helpers.mapping](robot_grasp__ui__dashboard__helpers__mapping.md) (weight 10; imports 5; calls 5; symbols: sensor_sync_group_signature;sensor_sync_group_map;sensor_sync_representatives;synced_sensor_peers_for_source;sensor_row_label)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 7; imports 0; calls 7; symbols: canonical_tip_material_profile;canonical_tip_body_type;default_tip_material_profile_for_family;tip_material_profile_params)
- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 4; imports 2; calls 2; symbols: infer_pid_gain_bounds;infer_lift_target_bounds)
- [robot_grasp.robotics.sensing.utils](robot_grasp__robotics__sensing__utils.md) (weight 4; imports 2; calls 2; symbols: list_sensor_model_options;available_sensor_names_from_xml)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 2; imports 2; calls 0)
- [robot_grasp.config.xml.controls](robot_grasp__config__xml__controls.md) (weight 2; imports 1; calls 1; symbols: infer_runtime_actuator_controls)
- [robot_grasp.robotics.sensing.presets](robot_grasp__robotics__sensing__presets.md) (weight 2; imports 1; calls 1; symbols: auto_sensor_overrides_for_xml)
- [robot_grasp.ui.dashboard.helpers.bounds](robot_grasp__ui__dashboard__helpers__bounds.md) (weight 2; imports 1; calls 1; symbols: infer_position_target_bounds)
- [robot_grasp.ui.dashboard.helpers.normalization](robot_grasp__ui__dashboard__helpers__normalization.md) (weight 2; imports 1; calls 1; symbols: clamp_float)

## Imported By

- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

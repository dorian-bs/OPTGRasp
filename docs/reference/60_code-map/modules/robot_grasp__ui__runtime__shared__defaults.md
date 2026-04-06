---
type: code-map-module
module: robot_grasp.ui.runtime.shared.defaults
source_path: src/robot_grasp/ui/runtime/shared/defaults.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.363138
instability: 0.076923
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: high
---

# robot_grasp.ui.runtime.shared.defaults

- Source file: `src/robot_grasp/ui/runtime/shared/defaults.py`
- In degree: 24
- Out degree: 2
- Hotspot score: 0.363138
- Instability: 0.076923

## Module Intent

- Role: Cross-thread state contract
- Why this module exists: Defines lock-protected shared state and persistence used by UI and physics threads.
- Sim-to-real impact: high
- Change risk: high
- Intent source: namespace (robot_grasp.ui.runtime.shared.*)

### LLM Guardrails

- Preserve lock-safe read/write boundaries.
- Keep persistence schema changes explicit and versioned.

### Primary Tests

- src/tests/test_shared_state_controller_io.py
- src/tests/test_runtime_sample_queue.py

## Imports

- [robot_grasp.robotics.control.defaults](robot_grasp__robotics__control__defaults.md) (weight 1; imports 1; calls 0)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 38; imports 1; calls 37; symbols: canonical_input_filter_method;canonical_object_material_preset;canonical_optimization_fidelity_profile;object_material_continuous_from_preset;optimization_preferences_defaults;object_material_params_from_continuous)
- [robot_grasp.ui.runtime.shared.state](robot_grasp__ui__runtime__shared__state.md) (weight 32; imports 1; calls 31; symbols: get;canonical_input_filter_method;canonical_object_material_preset;optimization_preferences_defaults;canonical_optimization_fidelity_profile;canonical_force_command_mode)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 23; imports 1; calls 22; symbols: canonical_input_filter_method;canonical_force_command_mode;mpc_q_to_log10;mpc_r_to_log10;mpc_q_from_log10;mpc_r_from_log10;canonical_object_material_preset;canonical_optimization_fidelity_profile)
- [robot_grasp.ui.dashboard.interaction.layout](robot_grasp__ui__dashboard__interaction__layout.md) (weight 9; imports 1; calls 8; symbols: get;mpc_q_to_log10;mpc_r_to_log10;canonical_optimization_fidelity_profile)
- [run.architecture.profile_max_timescale](run__architecture__profile_max_timescale.md) (weight 5; imports 1; calls 4; symbols: canonical_optimization_fidelity_profile;optimization_preferences_defaults)
- [run.architecture.profile_mpc_rate_horizon_speed](run__architecture__profile_mpc_rate_horizon_speed.md) (weight 5; imports 1; calls 4; symbols: canonical_optimization_fidelity_profile)
- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 5; imports 1; calls 4; symbols: canonical_optimization_fidelity_profile;canonical_input_filter_method)
- [run.architecture.profile_unified](run__architecture__profile_unified.md) (weight 4; imports 1; calls 3; symbols: canonical_optimization_fidelity_profile)
- [robot_grasp.optimization.core.evolution](robot_grasp__optimization__core__evolution.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;optimization_preferences_defaults)
- [robot_grasp.ui.dashboard.analysis.persistence](robot_grasp__ui__dashboard__analysis__persistence.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;get)
- [robot_grasp.ui.dashboard.analysis.plotting](robot_grasp__ui__dashboard__analysis__plotting.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;get)
- [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;canonical_force_command_mode)
- [run.architecture.profile_parallel_optimization](run__architecture__profile_parallel_optimization.md) (weight 3; imports 1; calls 2; symbols: optimization_preferences_defaults;canonical_optimization_fidelity_profile)
- [robot_grasp.optimization.variables.registry](robot_grasp__optimization__variables__registry.md) (weight 3; imports 1; calls 2; symbols: canonical_input_filter_method)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 3; imports 1; calls 2; symbols: canonical_object_material_preset;object_material_preset_params)
- [robot_grasp.ui.runtime.physics.mixins.loop](robot_grasp__ui__runtime__physics__mixins__loop.md) (weight 3; imports 1; calls 2; symbols: clamp_scenario_target_force;canonical_force_command_mode)
- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 2; imports 1; calls 1; symbols: optimization_preferences_defaults)
- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 2; imports 1; calls 1; symbols: optimization_preferences_defaults)
- [robot_grasp.ui.runtime.physics.mixins.sensor](robot_grasp__ui__runtime__physics__mixins__sensor.md) (weight 2; imports 1; calls 1; symbols: canonical_input_filter_method)
- [robot_grasp.ui.dashboard.interaction.runtime](robot_grasp__ui__dashboard__interaction__runtime.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.app](robot_grasp__ui__runtime__app.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.actuation](robot_grasp__ui__runtime__physics__mixins__actuation.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.bootstrap](robot_grasp__ui__runtime__physics__mixins__bootstrap.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.sensor_config](robot_grasp__ui__runtime__physics__sensor_config.md) (weight 1; imports 1; calls 0)

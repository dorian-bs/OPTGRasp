# Testing

Test organization and behavior contracts.

## Running Tests

```bash
# Full suite
python -m pytest src/tests -q

# Full sanity gate (compile + tests)
bash src/scripts/check_sanity.sh

# Exclude slow/integration tests
python -m pytest src/tests -q -m "not slow and not integration"
```

## Pytest Markers

| Marker | Description |
|--------|-------------|
| `slow` | Long-running tests — deselect with `-m "not slow"` |
| `integration` | Integration tests requiring MuJoCo runtime |
| `subprocess` | Tests that spawn subprocesses |
| `casadi` | Tests requiring CasADi solver setup |

## Test Coverage by Domain

### Control and Runtime

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_mpc_controller.py` | MPC solver output bounds, fallback, mode detection |
| `test_pid_controller.py` | PID gain response, slew limiting, phase awareness |
| `test_force_intent_policy.py` | Phase transitions, zero-target, release gating |
| `test_controller_lifecycle_mpc_horizon_refresh.py` | Lifecycle refresh on tuning/horizon changes |
| `test_physics_thread_gripper_mapping.py` | Topology mapping, actuator clamping |
| `test_physics_actuation.py` | Actuation mixin behavior |
| `test_physics_sensor_mixin.py` | Sensor mixin integration |
| `test_contact_prefilter_fast_obs.py` | Contact prefilter fast observation path |
| `test_runtime_sample_queue.py` | Telemetry queue bounds, reset clearing |
| `test_optimization_runtime_speed_scale.py` | Speed-scale cadence correctness |

### Sensor Modeling

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_sensor_physics_models.py` | N1/P1/A2 model correctness |
| `test_sensor_presets.py` | Preset construction and defaults |
| `test_sensor_channel_bounds.py` | Saturation and clipping |
| `test_sensor_sign_inference.py` | Force sign detection |
| `test_sensor_global_toggles.py` | Global enable/disable flags |
| `test_n1_multichannel_aggregation.py` | N1 multi-channel aggregation blending |
| `test_tangential_force_tracking.py` | Tangential/friction force decomposition |
| `test_kinematic_observations.py` | Velocity/acceleration observation extraction |

### UI and SharedState

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_shared_state_controller_io.py` | Cross-thread state read/write |
| `test_dashboard_helpers.py` | Normalization, bounds, layout |
| `test_dashboard_mixin_characterization.py` | Mixin composition contract |
| `test_dashboard_debug_panel.py` | Debug panel rendering |
| `test_ui_previous_run_pin.py` | Previous-run pin/overlay |
| `test_ui_previous_run_time_alignment.py` | Previous-run time alignment |
| `test_ui_sensor_override_updates.py` | Sensor override UI updates |

### Optimization

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_optimization_fitness_components.py` | Fitness scoring |
| `test_optimization_scenario_sampling.py` | Scenario selection determinism |
| `test_optimization_evolution_plot_data.py` | Evolution tracking |
| `test_optimization_scale_normalization.py` | Scale normalization |
| `test_optimization_event_driven_eval.py` | Event-driven evaluation |
| `test_optimization_parallel_worker_runtime.py` | Parallel worker isolation |
| `test_optimization_evolution_moving_average.py` | Evolution moving average tracking |
| `test_optimization_family_selector.py` | Sensor family selector |
| `test_optimization_convergence_detection.py` | CMA-ES convergence detection and early stopping |
| `test_optimization_cross_validation.py` | Scenario cross-validation and generalization gap |

### Configuration and XML

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_pinch_task_xml_paths.py` | XML path/string equivalence |
| `test_xml_builder.py` | XML construction correctness |
| `test_scenario_registry.py` | Scenario ID stability |
| `test_scenario_force_target_sync.py` | Force-target determinism |
| `test_defaults_modules.py` | Defaults surface consistency |
| `test_robot_profile_defaults.py` | Profile inference |
| `test_robot_control_plugins.py` | Plugin resolution |
| `test_xml_cache_thread_safe.py` | Thread-safe XML build cache |
| `test_path_env_overrides.py` | Environment variable path overrides |

### Governance

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_agentic_markdown_governance_contract.py` | Markdown frontmatter, naming |
| `test_hook_markdown_and_agentic_integrity_gates.py` | Hook gate behavior |
| `test_python_documentation_convention_contract.py` | Docstring convention |
| `test_hook_pipeline_contract.py` | Hook pipeline integrity |
| `test_agentic_context_budget.py` | Agent context budget compliance |
| `test_agentic_cross_surface_consistency.py` | Cross-surface consistency |
| `test_layer_constraints.py` | Dependency layer rules enforcement |

### Integration

| Test File | Behavior Contract |
|-----------|-------------------|
| `test_integration_headless.py` | Headless pipeline connectivity |
| `test_integration_optimization.py` | Mini CMA-ES end-to-end |
| `test_persistence_schema_validation.py` | JSON schema validation for persistence formats |

## Focused Test Commands

```bash
# Control safety
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

# UI/shared-state
python -m pytest src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

# Sensor modeling
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q

# Optimization
python -m pytest src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q
```

## Collaboration and Merge Quality

### Merge Checklist

1. Focused tests pass for touched domain.
2. No regressions in force/position mode switching.
3. SharedState schema versions bumped if payload semantics changed.
4. Docs updated if behavior contracts changed.

### Handoff Template

When handing off incomplete work, include: touched files, current test status, known regressions, next steps, and which validation commands to run.

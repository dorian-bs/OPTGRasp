---
type: doc
status: active
updated: 2026-04-09
tags: [testing, commands, validation]
---

> **Nav:** [Home](../index.md) / [Testing](.)
>
> [Test Organization](test-organization.md) | **Test Commands**

# Test Commands

Single canonical reference for all focused test commands by domain.

> **Source of truth:** `CLAUDE.md > Test Commands` is the canonical definition.
> This file mirrors those commands for convenient navigation from other docs.

## Full Suite

```bash
python -m pytest src/tests -q
```

## Control and Runtime

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
```

## UI and SharedState

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

## Sensor Modeling

```bash
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q
```

## Optimization

```bash
python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q
```

## Governance

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```

## Extended Domain Commands

### Control (full)

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_force_intent_policy.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_physics_thread_gripper_mapping.py \
  src/tests/test_shared_state_controller_io.py -q
```

### Sensor (full)

```bash
python -m pytest \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_channel_bounds.py \
  src/tests/test_sensor_sign_inference.py \
  src/tests/test_sensor_global_toggles.py -q
```

### Optimization (full)

```bash
python -m pytest \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scenario_sampling.py \
  src/tests/test_optimization_evolution_plot_data.py \
  src/tests/test_optimization_convergence_detection.py \
  src/tests/test_optimization_cross_validation.py -q
```

### Robot Onboarding

```bash
python -m pytest \
  src/tests/test_robot_profile_defaults.py \
  src/tests/test_robot_control_plugins.py \
  src/tests/test_physics_thread_gripper_mapping.py \
  src/tests/test_pinch_task_xml_paths.py -q
```

## Fast Iteration

```bash
# Skip slow tests (95% faster) — recommended for development
python -m pytest src/tests -q -m "not slow"

# Skip slow + subprocess tests (97% faster) — unit tests only
python -m pytest src/tests -q -m "not slow and not subprocess"
```

## See Also

> See [Test Organization](test-organization.md) for coverage map and merge checklist.
> See [Troubleshooting](../reference/troubleshooting.md) for diagnosing test failures.

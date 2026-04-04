---
type: guide
status: active
updated: 2026-04-05
tags: [usage, testing, coverage]
---

# Test Coverage Map

This document maps major test files to behavior contracts in OPT.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [Getting Started](./getting-started.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Optimization + Validation](./optimization-and-validation.md)

## Why this map exists

When behavior changes, contributors should run the subset that protects the touched contract, then run full suite before merge.

## Core runtime and persistence

- `src/tests/test_shared_state_controller_io.py`
  - thread-safe shared-state writes/reads
  - persistence payload round-trip behavior

- `src/tests/test_ui_previous_run_pin.py`
- `src/tests/test_ui_previous_run_time_alignment.py`
  - previous-run overlay persistence and alignment

- `src/tests/test_ui_sensor_override_updates.py`
  - UI sensor override propagation to runtime state

## Control contracts

- `src/tests/test_pid_controller.py`
  - PID stepping, saturation, filtering behavior

- `src/tests/test_mpc_controller.py`
  - MPC initialization, bounds, fallback-safe behavior

- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py`
  - controller refresh on lifecycle/horizon changes

## Scenario and profile contracts

- `src/tests/test_scenario_registry.py`
  - registry integrity, aliases, label/id mapping

- `src/tests/test_scenario_force_target_sync.py`
  - scenario target-force timeline consistency

- `src/tests/test_robot_profile_defaults.py`
- `src/tests/test_robot_control_plugins.py`
  - profile detection and plugin mapping stability

## Sensor contracts

- `src/tests/test_sensor_physics_models.py`
  - family routing and processor behavior

- `src/tests/test_sensor_presets.py`
  - preset defaults and family-specific configuration

- `src/tests/test_sensor_channel_bounds.py`
- `src/tests/test_sensor_sign_inference.py`
- `src/tests/test_sensor_global_toggles.py`
  - clipping, sign inference, and global runtime toggles

## XML and environment contracts

- `src/tests/test_pinch_task_xml_paths.py`
  - include/path handling and path-resolution behavior

- `src/tests/test_xml_builder.py`
  - XML filtering/scaling and sensor toggling behavior

- `src/tests/test_physics_thread_gripper_mapping.py`
  - actuator mapping and topology routing in physics thread

## Optimization contracts

- `src/tests/test_optimization_family_selector.py`
  - family selection UI + persistence semantics

- `src/tests/test_optimization_scale_normalization.py`
  - mixed-scale candidate normalization behavior

- `src/tests/test_optimization_scenario_sampling.py`
  - scenario sampling and reproducibility controls

## Suggested Test Commands

```bash
# Full suite
python -m pytest src/tests -q

# Runtime + control focused
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_pid_controller.py \
  src/tests/test_mpc_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Sensor + XML focused
python -m pytest \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_xml_builder.py \
  src/tests/test_pinch_task_xml_paths.py -q

# Optimization focused
python -m pytest \
  src/tests/test_optimization_family_selector.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_scenario_sampling.py -q
```

## Current Gaps to Watch

- long-duration stability and performance regressions under very long runs
- race-condition behavior under heavy UI interaction bursts
- full end-to-end optimization replay validation against stored result bundles

# Configuration

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

## Scenario Configuration

Scenario definitions live in `src/robot_grasp/config/scenarios/registry.py` as `ScenarioDefinition` entries.

Scenarios:

- `manual_hold`
- `lift_cycle`
- `squeeze_hold`
- `grip_pulses`

Legacy aliases are mapped internally (for example `bench_lift`, `bench_lift_pos`, `squeezing`).

To add a scenario:

1. Define time/keyframe channels.
2. Add a new entry in `SCENARIO_REGISTRY` (`registry.py`).
3. Add optional force-target and default camera metadata.
4. Validate behavior through `run/benchmarks/run_ui.py`.

## Robot Profiles and XML Matching

`src/robot_grasp/config/robot_profiles.py` controls:

- XML signature-based profile resolution,
- default camera + scenario selection,
- actuator binding inference,
- sensor token rules.

Runtime emits compatibility/debug context (profile resolved, fallback status, camera profile) in console and UI debug panel.

To add support for a new robot family:

1. Add/update `RobotProfile` metadata.
2. Add signature tokens for XML matching.
3. Add default camera/scenario if needed.
4. Extend sensor rules for naming differences.
5. Validate in UI debug and control/plot behavior.

## Controller Profile Persistence

Profile files:

- `src/robot_grasp/config/controller/*.json`

Setup recipe files:

- `src/robot_grasp/config/controller/setup_recipes/*.json`

Last-used sidecar metadata:

- `src/robot_grasp/config/controller/.last_profile.json`
- `src/robot_grasp/config/controller/.last_xml.json`
- `src/robot_grasp/config/controller/setup_recipes/.last_setup_recipe.json`

Persistence schema key:

- `schema_version`

Key persisted groups:

- control path and targets,
- PID/MPC parameters,
- shared limits,
- topology distribution,
- scenario coupling fields,
- XML actuator values,
- sensor model overrides,
- plot layout and y-range settings.

Protected defaults:

- `default_config.json`
- `default_setup_recipe.json`

## XML-Driven Runtime Controls

The actuator panel is derived from active XML `<actuator>` entries:

- one slider per actuator (by actuator `name`),
- bounds from actuator `ctrlrange`,
- include-aware behavior when XML uses `<include>`.

Position mode commands are sourced from these XML-derived slider values.

## XML Custom Numeric Overrides

Read from `<custom><numeric .../></custom>` and consumed by runtime/profile helpers.

Common keys:

- force polarity: `gripper_force_sign`, `gripper_left_sign`, `gripper_right_sign`
- topology override: `gripper_topology`
- sensor sign overrides:
  - global: `sensor_force_sign`, `force_sensor_sign`
  - tactile: `tactile_force_sign`, `touch_force_sign`
  - torque/tendon: `torque_force_sign`, `tendon_force_sign`
  - per-sensor: `sensor_sign_<normalized_sensor_name>`

## Important Paths

- XML assets: `data/assets/`
- Sensor datasets: `data/sensor_models/sensor_data/`
- Plot outputs: `data/plots/`
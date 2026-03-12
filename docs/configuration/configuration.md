# Configuration

**Navigation:** [README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Code Reference](../reference/code_reference.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

## 1) Configuration Sources

- Controller profiles: `src/robot_grasp/robotics/control/control_profiles/*.json`
- Setup recipes: `src/robot_grasp/robotics/control/control_profiles/setup_recipes/*.json`
- Last-used metadata:
  - `src/robot_grasp/robotics/control/control_profiles/.last_profile.json`
  - `src/robot_grasp/robotics/control/control_profiles/.last_xml.json`
  - `src/robot_grasp/robotics/control/control_profiles/setup_recipes/.last_setup_recipe.json`

## 2) Scenario Configuration

Scenario registry lives in `src/robot_grasp/benchmarks/scenarios/registry.py`.

Base scenarios include:

- `manual_hold`
- `lift_cycle`
- `squeeze_hold`
- `grip_pulses`

Legacy aliases are still mapped for compatibility.

## 3) Robot Profile Resolution

`src/robot_grasp/robots/profiles.py` controls:

- XML signature matching
- profile defaults (camera/scenario)
- sensor naming/layout rules
- actuator/binding defaults

`src/robot_grasp/robots/control_plugins.py` adds declarative control selection hints for robot families.

## 4) Persisted State Groups

`SharedState` persistence stores:

- controller path and targets
- PID/MPC parameter groups
- output/rate limits
- topology distribution fields
- XML actuator values
- sensor model overrides
- plot layout/range settings

`schema_version` is required for forward migration handling.

## 5) XML-Driven Controls

Runtime actuator controls are inferred from XML `<actuator>` definitions:

- control names from actuator `name`
- bounds from actuator `ctrlrange`
- include-aware parsing for XML `<include>` structures

Position mode uses these inferred actuator controls directly.

## 6) XML Custom Numeric Keys

Read from `<custom><numeric .../></custom>` via `core/xml.py`.

Common keys:

- Gripper sign: `gripper_force_sign`, `gripper_left_sign`, `gripper_right_sign`
- Topology override: `gripper_topology`
- Sensor sign defaults: `sensor_force_sign`, `force_sensor_sign`
- Modality sign overrides: `tactile_force_sign`, `touch_force_sign`, `torque_force_sign`, `tendon_force_sign`
- Per-sensor sign override: `sensor_sign_<normalized_sensor_name>`

## 7) Change Protocol

When modifying configuration schema:

1. Update persistence defaults/migration in `SharedState`.
2. Update relevant profile/setup JSON defaults.
3. Update this document and `docs/control/controllers.md` if control fields changed.
4. Validate by loading/saving a profile and setup recipe in UI.
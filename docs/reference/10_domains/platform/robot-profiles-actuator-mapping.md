---
type: reference
domain: platform
status: active
updated: 2026-04-05
tags: [platform, robots, profiles, topology, actuators]
---

# Robot Profiles and Actuator Mapping

## Related

- [Domain References](../domains-index.md)
- [Control and Robot Onboarding](../../../simulator-usage/control-and-robot-onboarding.md)
- [Control Architecture and Force Intent](../control/control-architecture-force-intent.md)
- [Configuration and Scenario Setup](./configuration-scenario-setup.md)

## Why This Note Exists

OPT does not treat every XML as a one-off runtime target. It infers robot profile, sensor layout, control plugin, and actuator topology so the same control and sensing code can work across related morphologies.

This domain is the main onboarding surface for new robot XML assets.

## Primary Modules

- `robot_grasp.robotics.robots.profiles`
- `robot_grasp.robotics.robots.control_plugins`
- `robot_grasp.robotics.control.inference.topology`
- `robot_grasp.robotics.control.inference.actuator_limits`
- `robot_grasp.config.scenarios.runtime`

## Core Flow

### 1. Infer the robot profile

`robot_grasp.robotics.robots.profiles` scores XML content against profile token sets and resolves a `RobotProfile`.

The profile provides default hints such as:

- default scenario
- default camera profile
- optional default controller profile

The key design choice is that profile selection is based on XML content and naming tokens, not only filenames.

### 2. Infer sensor layout

The same module groups available sensors into a `SensorLayout` using profile-specific token rules.

That layout tells runtime which sensors should be treated as:

- tactile channels
- left-side torque channels
- right-side torque channels
- aggregate torque channels for plotting

### 3. Resolve the control plugin

`robot_grasp.robotics.robots.control_plugins` resolves a lightweight `RobotControlPlugin` manifest for the active XML.

The plugin is morphology-focused and influences runtime discovery of:

- tactile sensor tokens
- gripper actuator tokens
- preferred grasp-site tokens
- excluded task actuator tokens

### 4. Infer actuator topology and control limits

Control inference modules then map scalar control intent onto the active robot shape by inferring:

- bilateral, single-actuator, or multi-actuator topology
- actuator direction signs
- lift target bounds from `ctrlrange`
- XML numeric overrides when heuristics are insufficient

## Usage and Extension Guidance

### Onboard a new robot family

Follow this order:

1. improve XML naming first
2. add or refine `RobotProfile` tokens
3. add sensor-token rules only if the default rules are not enough
4. add or refine a `RobotControlPlugin`
5. add XML numeric overrides only when token-based inference is still ambiguous

This keeps onboarding mostly declarative and avoids growing runtime-specific special cases.

### Debug a profile or plugin mismatch

Use the profile and plugin detection reports first. They are the intended observability surface for explaining why runtime chose a given profile or plugin.

If the reports are ambiguous, fix the token sets or the XML naming. Do not patch around the ambiguity in downstream control code.

## Guardrails

- Keep token matching explicit and deterministic.
- Prefer canonical profile IDs over compatibility aliases.
- Keep task-actuator exclusions separate from gripper-actuator discovery.
- Preserve `ctrlrange`-driven control-limit inference.
- Avoid morphology-specific branches in the controller when a profile or plugin manifest can own the rule.

## Primary Tests

- `src/tests/test_robot_profile_defaults.py`
- `src/tests/test_robot_control_plugins.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_pinch_task_xml_paths.py`
---
type: doc
status: active
updated: 2026-04-09
tags: [guide, robot, xml, onboarding]
---

> **Nav:** [Home](../index.md) / [Guides](.)
>
> **Robot Onboarding** | [Tuning Controllers](tuning-controllers.md) | [Adding Sensors](adding-sensor-families.md)

# Robot and XML Onboarding

How to add new robot models and tune controller profiles.

## Profile Inference

OPT infers robot profiles from XML content using token scoring. Profile determines default scenario, camera, control plugins, sensor layout, and actuator topology.

**Modules:**
- `robotics/robots/profiles.py` — `RobotProfile`, `BindingSpec`, `SensorLayout` dataclasses
- `robotics/robots/control_plugins.py` — robot-specific plugin resolution

## Onboarding a New Robot XML

### 1. Improve naming for inference

Use explicit tokens in actuator/sensor names:

| Concept | Tokens |
|---------|--------|
| Side | `left`, `right`, `_l`, `_r` |
| Gripper | `grip`, `finger`, `claw` |
| Lift axis | `lift` |
| Tactile | `touch`, `tactile`, `fingertip`, `pad` |
| Torque | `torque`, `tendon`, `joint_torque` |

### 2. Add or update robot profile

- Update profile metadata and XML signature hints.
- Set default scenario and camera behavior.

### 3. Verify plugin mapping

- Ensure control plugin resolves correctly.
- Verify actuator discovery and control bounds extraction.

### 4. Add numeric overrides (only when needed)

Use XML custom numerics when heuristics are ambiguous: force sign overrides, sensor sign overrides, topology/binding hints.

## XML-Driven Controls

Controllable actuator fields are inferred from XML definitions and their `ctrlrange`. Position mode uses inferred controls directly. Include-aware parsing resolves nested XML assets consistently.

## Persistence

- Controller profiles: `data/control_profiles/*.json`
- Setup recipes: `data/control_profiles/setup_recipes/*.json`
- Last-used pointers persisted for profile, XML, and recipe.
- Schema versions must be explicit when serialized semantics change.

## Verification Checklist

1. Load XML and inspect compatibility metadata.
2. Validate force direction in Force and Position modes.
3. Validate tactile and torque channel behavior.
4. Save and reload profile + recipe.
5. Run focused tests (see [Test Commands](../testing/test-commands.md)).

> See [Troubleshooting](../reference/troubleshooting.md) for common onboarding failure patterns.
> See [Runtime Architecture](../design/runtime-architecture.md) for XML loading and boot sequence.

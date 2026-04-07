# Robot and XML Onboarding

How to add new robot models and tune controller profiles.

## Profile Inference

OPT infers robot profiles from XML content using token scoring. Profile determines default scenario, camera, control plugins, sensor layout, and actuator topology.

**Modules:**
- `robotics/robots/profiles.py` - `RobotProfile`, `BindingSpec`, `SensorLayout` dataclasses
- `robotics/robots/control_plugins.py` - robot-specific plugin resolution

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
5. Run tests:

```bash
python -m pytest \
  src/tests/test_robot_profile_defaults.py \
  src/tests/test_robot_control_plugins.py \
  src/tests/test_physics_thread_gripper_mapping.py \
  src/tests/test_pinch_task_xml_paths.py -q
```

## Common Failure Patterns

- Weak XML naming causes fallback profile selection.
- Stale persistence payload after schema updates.
- Include/path mismatch for moved XML assets.
- Missing surrogate artifact for A2 modeled channels.

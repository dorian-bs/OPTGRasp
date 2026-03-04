# New Robot Onboarding

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

This guide covers how to bring a new robot XML into OPT quickly and safely.

## Automatic Behavior on First Load

When a new XML is selected in `run/benchmarks/run_ui.py`, runtime attempts automatic inference for:

- profile match from XML content,
- scenario/camera defaults,
- actuator topology and bindings,
- lift bounds,
- sensor channels/layout.

Fallbacks are applied when profile resolution is incomplete.

## Fast Onboarding Workflow

### Step 1: Start with naming hygiene (no code edits)

Use explicit names in XML for actuators/joints/sensors:

- side tokens: `left`, `right`, `_l`, `_r`
- gripper tokens: `finger`, `grip`, `claw`
- lift tokens: `lift`
- tactile tokens: `tactile`, `touch`, `fingertip`, `tip`, `pad`
- torque tokens: `torque`, `tendon`, `joint_torque`

Good naming often avoids any Python changes.

### Step 2: Add a profile for deterministic defaults

Edit `src/robot_grasp/config/robot_profiles.py`:

1. add `RobotProfile` metadata,
2. add XML signature tokens,
3. add default camera/scenario,
4. add sensor rule overrides if needed.

### Step 2b: Add a control plugin manifest (recommended)

Edit `src/robot_grasp/config/robot_control_plugins.py` and add a `RobotControlPlugin` entry for the new family:

- `profile_ids` and/or `xml_tokens` for selection,
- `tactile_sensor_tokens` for force channel discovery,
- `gripper_actuator_tokens` for topology and additional-finger detection,
- `preferred_grasp_site_tokens` and task actuator exclusion hints for future task-space stacks.

This keeps runtime behavior declarative and avoids hard-coding robot-specific names in the physics loop.

### Step 3: Add XML custom numerics (optional)

Use `<custom><numeric .../></custom>` for polarity/topology/sign overrides, including per-sensor sign keys.

## What to Verify in UI/Debug

- compatibility report fields (resolved profile and fallback status),
- correct camera and scenario defaults,
- correct actuator motion directions,
- expected torque/tactile channels in plots.

## Common Failure Cases

- XML parse/load failure in MuJoCo,
- missing `.mat` file for non-ideal sensor model,
- ambiguous names leading to generic fallback mappings.

## Validation Checklist

1. Load XML and inspect debug compatibility fields.
2. Exercise force/position controls and confirm intended motion.
3. Confirm sensor channels and plots are populated correctly.
4. Save/reload a setup recipe and verify persisted behavior.
5. If mapping is still off, add profile tokens/rules and retest.

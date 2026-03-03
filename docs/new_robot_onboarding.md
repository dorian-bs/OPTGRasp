# New Robot Onboarding

**Navigation:** [Project README](../README.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [New Robot Onboarding](new_robot_onboarding.md) · [Docs Maintenance](docs_maintenance.md)

This guide explains what happens when you load a robot XML the code has never seen before, and how to make it work well with minimal edits.

## What Works Automatically

When you select a new XML in `tuning_ui.py`, the runtime tries to infer behavior from XML content and actuator/sensor names.

- XML discovery: all `.xml` files under `workspace/assets/` are listed (except excluded folders)
- Scenario default: inferred from profile; startup in tuner then resets to `manual_hold`
- Camera fallback: `workspace_default` camera if no profile is resolved
- Lift bounds: inferred from position actuator/joint names containing `lift`, else fallback to `(-0.15, 0.10)`
- PID bounds: generic shared bounds
- Gripper topology: inferred from actuator names (`left/right`, `finger/grip/claw`) or actuator-count fallback
- Sensor layout: inferred from sensor names using token rules; torque channels default to `ideal`, tactile channels default to `N1_normal`

## Compatibility Report (Debug)

The runtime now emits a compatibility report each load:

- Console line: `[Compatibility] profile=... resolved=... camera=... fallback_defaults=...`
- UI Debug panel fields:
  - `detected profile`
  - `camera profile`

If `resolved=False` or `fallback_defaults=True`, your XML is running on generic defaults.

## How to Make a New Robot Work Better

### 1) Improve naming in XML (no code changes)

Use descriptive names for actuators/sensors/joints:

- Left/right split: include `left` / `right` (or `_l` / `_r`)
- Gripper actuator hints: include `finger`, `grip`, or `claw`
- Lift axis hints: include `lift` in actuator/joint names
- Sensor hints:
  - tactile: `tactile`, `touch`, `fingertip`, `tip`, `pad`
  - torque: `torque`, `tendon`, `joint_torque`

Good naming alone is usually enough for safe defaults.

### 2) Add a profile for precision defaults (small code change)

In `src/opt_grasp/config/robot_profiles.py`:

1. Add a `RobotProfile` entry to `_PROFILES`
2. Add matching signature tokens in `_PROFILE_SIGNATURE_TOKENS`
3. Optionally add sensor rules in `_PROFILE_SENSOR_RULES`
4. Optionally add camera preset in `_CAMERA_PROFILES`

This gives deterministic camera/scenario/rule selection for your robot family.

### 3) Use XML custom numerics for fine control (no Python edits)

Supported in `<custom><numeric .../></custom>`:

- force signs: `gripper_force_sign`, `gripper_left_sign`, `gripper_right_sign`
- topology: `gripper_topology`
- sensor signs: `sensor_force_sign`, `tactile_force_sign`, `torque_force_sign`, channel-specific `sensor_sign_<name>`

## Common Failure Modes

- XML fails to parse/load in MuJoCo -> environment creation fails
- Custom non-ideal sensor model without corresponding `.mat` file -> `FileNotFoundError`
- Ambiguous actuator/sensor naming -> runtime works, but with less accurate inferred mapping

## Suggested Validation Checklist

1. Load XML and check Debug panel compatibility fields
2. Confirm camera and scenario defaults are expected
3. Move force/position controls and verify correct joints respond
4. Verify torque/tactile channels populate expected plots
5. Save and reload a setup recipe to confirm persistence behavior
6. If behavior is off, improve XML names first; add profile tokens second

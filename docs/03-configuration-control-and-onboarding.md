# Configuration, Control, and Onboarding

**Navigation:** [Platform Guide](./01-platform-guide.md) · [Architecture and Code Map](./02-architecture-and-code-map.md) · [Sensor Modelling Roadmap](./05-sensor-modelling-roadmap.md) · [Control Modelling Roadmap (Compact)](./10-control-modelling-roadmap.md)

This file consolidates configuration schema, controller behavior, and new-robot onboarding into one operational guide.

## 1) Configuration Sources

Primary configuration files and state:

- Controller profiles: `src/robot_grasp/robotics/control/control_profiles/*.json`
- Setup recipes: `src/robot_grasp/robotics/control/control_profiles/setup_recipes/*.json`
- Last-used records:
  - `.last_profile.json`
  - `.last_xml.json`
  - `.last_setup_recipe.json`

Scenario configuration is rooted in scenario registry definitions and aliases.

## 2) Shared Persistence Groups

`SharedState` persists:

- selected controller path and key targets,
- PID/MPC parameter groups,
- runtime output/rate limits,
- topology distribution fields,
- XML actuator control values,
- sensor model overrides,
- plot and layout settings.

Keep `schema_version` explicit and updated whenever persistence semantics change.

## 3) Control Stack (How Commands Become Actuation)

```text
Intent Policy -> Controller (PID/MPC) -> Topology Mapping -> Runtime Clamp -> MuJoCo ctrl
```

### Layer responsibilities

- Intent policy defines pre-contact/contact/release behavior.
- Controller computes scalar command.
- Topology inference distributes command across actuators.
- Runtime enforces limits and publishes final controls.

### Key parameter clusters

- Path selection: `controller_type`, `control_mode`, `force_command_mode`
- PID: `pid_kp`, `pid_ki`, `pid_kd`
- MPC: `mpc_horizon`, `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`
- Shared constraints: `out_limit`, `max_vel`
- Topology distribution: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`

## 4) Practical Tuning Sequence

1. Choose scenario and XML profile.
2. Validate sign and topology inference in debug outputs.
3. Tune `out_limit` and `max_vel` first.
4. Tune PID or MPC gains/weights second.
5. Validate on scripted scenarios and persisted recipes.

## 5) New Robot Onboarding Workflow

### Step A: XML naming hygiene

Prefer clear tokens for robust inference:

- side: `left`, `right`, `_l`, `_r`
- gripper: `grip`, `finger`, `claw`
- lift: `lift`
- tactile: `touch`, `tactile`, `fingertip`, `pad`
- torque: `torque`, `tendon`, `joint_torque`

### Step B: robot profile

Add/update profile metadata, XML signature tokens, and default scenario/camera behavior.

### Step C: control plugin

Define profile/token selectors and actuator/sensor token hints in robot control plugins.

### Step D: optional XML numeric overrides

Use `<custom><numeric .../></custom>` keys to force signs/topology when inference is ambiguous.

## 6) XML-Driven Runtime Controls

Runtime actuator controls are inferred from XML actuator definitions:

- names from actuator identifiers,
- limits from control ranges,
- include-aware parsing for XML trees with includes.

Position mode directly uses inferred actuator controls.

## 7) Verification Checklist

For any control/config/onboarding change:

1. Load XML in UI and inspect compatibility/debug fields.
2. Validate actuator directions in force and position modes.
3. Validate tactile/torque channel behavior in plots.
4. Save and reload setup recipe.
5. Run tests:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_robot_profile_defaults.py -q
python -m pytest src/tests -q
```

## 8) Typical Failure Patterns

- ambiguous naming that triggers generic fallback mappings,
- persistence mismatch after schema changes,
- include/path edge cases in XML loading,
- missing sensor model data/artifacts for modeled runs.

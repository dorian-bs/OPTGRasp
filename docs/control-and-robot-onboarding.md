# Control and Robot Onboarding

This guide connects configuration, controller behavior, and XML onboarding in one place.

**Navigation:** [Home](../README.md) · [Getting Started](./getting-started.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Collaboration](./collaboration-playbook.md) · [Paper Summary](./paper-summary-hardman-2025.md) · [Graph Analysis](./reference/codebase-graph-analysis.md) · [Modularization](./reference/modularization-program.md) · [N1 Equations](./reference/n1-equation-sheet.md)

## Configuration sources

Main files/state buckets:

- controller profiles: `src/robot_grasp/robotics/control/control_profiles/*.json`
- setup recipes: `src/robot_grasp/robotics/control/control_profiles/setup_recipes/*.json`
- persisted last-used files:
  - `.last_profile.json`
  - `.last_xml.json`
  - `.last_setup_recipe.json`

Scenario defaults and aliases come from the scenario registry.

## What shared state persists

`SharedState` persists:

- selected controller path and targets
- PID/MPC parameter groups
- runtime output/rate limits
- topology distribution fields
- XML actuator control values
- sensor-model overrides
- plot/layout settings

Keep `schema_version` explicit whenever persistence semantics change.

## Control stack at runtime

```text
Intent policy -> Controller (PID/MPC) -> Topology mapping -> Runtime clamp -> MuJoCo ctrl
```

Responsibilities:

- intent policy: pre-contact/contact/release shaping
- controller: scalar command generation
- topology inference: actuator distribution
- runtime clamp: safety limits before final control write

Key parameters:

- path selection: `controller_type`, `control_mode`, `force_command_mode`
- PID: `pid_kp`, `pid_ki`, `pid_kd`
- MPC: `mpc_horizon`, `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`
- shared limits: `out_limit`, `max_vel`
- topology: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`

## Practical tuning order

1. Pick scenario + XML profile.
2. Validate sign/topology inference in debug outputs.
3. Tune `out_limit` and `max_vel` first.
4. Tune PID or MPC gains/weights second.
5. Validate on scripted scenarios and persisted recipes.

## New robot onboarding

Step A: XML naming that helps inference

- side: `left`, `right`, `_l`, `_r`
- gripper: `grip`, `finger`, `claw`
- lift: `lift`
- tactile: `touch`, `tactile`, `fingertip`, `pad`
- torque: `torque`, `tendon`, `joint_torque`

Step B: robot profile

- add/update profile metadata
- add XML signature tokens
- define default scenario/camera behavior

Step C: control plugin

- define profile/token selectors
- add actuator and sensor token hints

Step D: optional numeric overrides

Use `<custom><numeric .../></custom>` keys to force signs/topology when inference is ambiguous.

## XML-driven runtime controls

Runtime actuator controls are inferred directly from XML actuator definitions:

- names from actuator identifiers
- limits from actuator control ranges
- include-aware XML parsing for full trees

Position mode uses inferred actuator controls directly.

## Verification checklist

1. Load XML in UI and inspect compatibility/debug fields.
2. Validate actuator directions in both force and position modes.
3. Validate tactile/torque channels in plots.
4. Save and reload setup recipe.
5. Run tests:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_robot_profile_defaults.py -q
python -m pytest src/tests -q
```

## Common failure patterns

- ambiguous XML naming causing generic fallback mappings
- persistence mismatch after schema updates
- include/path edge cases in XML loading
- missing sensor artifacts/data for modeled runs

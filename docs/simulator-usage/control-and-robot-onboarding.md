---
type: guide
status: active
updated: 2026-04-05
tags: [usage, control, onboarding]
---

# Control and Robot Onboarding

This guide covers controller tuning, profile inference, and XML onboarding.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [Getting Started](./getting-started.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Control Modeling](./control-modeling.md) · [Optimization + Validation](./optimization-and-validation.md)

## Configuration and Persistence Surfaces

Primary persistence locations:

- controller profiles: `src/robot_grasp/robotics/control/control_profiles/*.json`
- setup recipes: `src/robot_grasp/robotics/control/control_profiles/setup_recipes/*.json`
- runtime pointers and UI preferences: JSON files managed by `SharedState`

Last-used pointers are persisted for profile, XML, and setup recipe. Plot, sensor, and optimization preferences are also persisted.

Whenever serialized semantics change, keep schema versions explicit in `SharedState` constants.

## Runtime Control Stack

```text
Force intent policy -> PID/MPC -> topology mapping -> runtime clamp -> MuJoCo ctrl
```

Key roles:

- force intent policy: phase-aware shaping (pre-contact, track, release)
- PID/MPC: scalar command generation
- topology mapping: scalar -> multi-actuator distribution
- clamp/rate gates: final safety limits before actuator write

Most-used parameters:

- controller selection: `controller_type`, `control_mode`, `force_command_mode`
- PID gains: `pid_kp`, `pid_ki`, `pid_kd`
- MPC tuning: `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`, `mpc_horizon`
- generic limits: `out_limit`, `max_vel`
- topology: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`

## Recommended Tuning Sequence

1. Choose XML and scenario.
2. Validate inferred profile/sign/topology in debug output.
3. Set safe output/rate limits first.
4. Tune PID or MPC gains/weights second.
5. Validate across at least `manual_hold`, `squeeze_hold`, and `grip_pulses`.
6. Save profile + setup recipe and confirm reload behavior.

## Robot/XML Onboarding Procedure

### A. Improve naming for inference

Use explicit actuator/sensor tokens where possible:

- side: `left`, `right`, `_l`, `_r`
- gripper: `grip`, `finger`, `claw`
- lift axis: `lift`
- tactile: `touch`, `tactile`, `fingertip`, `pad`
- torque/tendon: `torque`, `tendon`, `joint_torque`

### B. Add or update robot profile

- update profile metadata and XML signature hints
- set default scenario and default camera behavior for that profile

### C. Verify plugin mapping

- ensure control plugin resolves correctly
- verify actuator discovery and control bounds extraction

### D. Add numeric overrides only when needed

Use XML custom numerics when heuristics are ambiguous:

- force sign overrides
- sensor sign overrides
- topology/binding hints

## XML-Driven Controls

At runtime, controllable actuator fields are inferred from XML definitions and their `ctrlrange`. Position mode uses these inferred controls directly.

Include-aware parsing is used so nested XML assets resolve consistently.

## Verification Checklist

1. Load XML and inspect compatibility metadata.
2. Validate force direction in Force and Position modes.
3. Validate tactile and torque channel behavior.
4. Save and reload profile + recipe.
5. Run onboarding regression tests:

```bash
python -m pytest \
  src/tests/test_robot_profile_defaults.py \
  src/tests/test_robot_control_plugins.py \
  src/tests/test_physics_thread_gripper_mapping.py \
  src/tests/test_pinch_task_xml_paths.py -q
```

## Common Failure Patterns

- weak XML naming causes fallback profile selection
- stale persistence payload after schema updates
- include/path mismatch for moved XML assets
- missing surrogate artifact for A2 modeled channels

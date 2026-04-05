---
type: reference
domain: control
status: active
updated: 2026-04-05
tags: [control, pid, mpc, force-intent, topology]
---

# Control Architecture and Force Intent

## Related

- [Domain References](../domains-index.md)
- [Control Modeling](../../../simulator-usage/control-modeling.md)
- [Control and Robot Onboarding](../../../simulator-usage/control-and-robot-onboarding.md)
- [Physics Loop Determinism](../runtime/physics-loop-determinism.md)

## Why This Note Exists

The control stack is the core closed-loop behavior layer for OPT. It turns measured force into bounded actuator commands while preserving realistic pre-contact, contact-tracking, and release behavior.

This note explains the stable architecture around PID, MPC, and force-intent shaping rather than the internals of any one controller class.

## Primary Modules

- `robot_grasp.robotics.control.force_intent`
- `robot_grasp.robotics.control.pid`
- `robot_grasp.robotics.control.mpc`
- `robot_grasp.robotics.control.defaults`
- `robot_grasp.robotics.control.inference.topology`
- `robot_grasp.ui.runtime.physics.mixins.control_lifecycle`
- `robot_grasp.ui.runtime.physics.mixins.actuation`

## Core Flow

Runtime control stack:

```text
force intent policy -> PID/MPC -> topology mapping -> runtime clamp -> MuJoCo ctrl
```

### 1. Force-intent shaping

`ForceIntentPolicy` is the shared high-level phase logic used by both controller paths.

Its phases are:

- `PRECONTACT`
- `TRACK`
- `RELEASE`

It owns important behavior-contract details such as:

- zero-target touch handling
- release contact debounce and hysteresis
- low-force pre-contact close floor
- deterministic tracking-output bounds for non-release targets

### 2. Controller implementation

The active controller is either:

- `PIDController` for the stable low-complexity baseline
- `RobustGraspMPC` for mode-aware constrained control

MPC currently distinguishes between contact modes such as `NO_CONTACT`, `RIGID`, and `SOFT_ELASTIC`, and is expected to keep fallback behavior explicit when the solver path is not usable.

### 3. Controller input signal

Controllers do not consume an arbitrary raw tactile scalar. They consume the runtime smart-force signal after sensor processing and optional input filtering.

Current filter methods include:

- `lpf`
- `abg`
- `robust_lpf`

This is part of the control contract because unstable filter behavior can create overshoot or chatter even when the core controller math is correct.

### 4. Topology and actuator distribution

The controller produces scalar intent. Runtime then maps that intent across the active robot topology and actuator directions before writing bounded control values into MuJoCo.

This keeps morphology-specific effort routing outside the controller math.

### 5. Lifecycle and cadence

`PhysicsThreadControlLifecycleMixin` is the canonical place where runtime:

- instantiates the active controller
- syncs UI/shared-state tuning into the live controller
- refreshes controller scheduling after sampling-rate or horizon changes
- preserves one coherent control snapshot per runtime tick

## Usage and Extension Guidance

### Tune existing behavior

Use defaults and runtime/shared-state controls first.

Only change controller internals when the behavior defect cannot be resolved by:

- target shaping
- explicit bounds
- correct sampling rate
- correct topology mapping
- correct smart-force filtering

### Add a new control behavior

Prefer extending one of the existing contract surfaces over adding a side branch:

- phase behavior belongs in `force_intent.py`
- scalar closed-loop math belongs in the controller class
- topology routing belongs in topology or actuation helpers
- runtime parameter synchronization belongs in `control_lifecycle.py`

### Avoid common failure modes

- do not mix morphology-specific logic into PID or MPC
- do not hide fallback behavior in exception handlers
- do not change controller cadence semantics accidentally when changing speed-scale logic

## Guardrails

- Keep output bounds and fallback semantics deterministic.
- Treat low-force oscillation and overshoot regressions as blocking issues.
- Keep controller refresh explicit on tuning, mode, and horizon changes.
- Preserve non-release output safety bounds.
- Keep smart-force filter behavior bounded and observable.

## Primary Tests

- `src/tests/test_pid_controller.py`
- `src/tests/test_mpc_controller.py`
- `src/tests/test_force_intent_policy.py`
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_shared_state_controller_io.py`
# Simulator Architecture

This document is the runtime contract for OPT.

**Navigation:** [Home](../../README.md) · [Usage Index](./INDEX.md) · [Getting Started](./getting-started.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Optimization + Validation](./optimization-and-validation.md)

## Runtime Topology

Two long-lived loops communicate through one shared state object:

1. UI loop (`UIManager`) for interaction, tuning, and persistence actions.
2. Physics loop (`PhysicsThread`) for MuJoCo stepping, control, and telemetry.

```text
UI widgets -> UIManager -> SharedState -> PhysicsThread -> MuJoCo env
                                              ^               |
                                              |               v
                           plot/render buffers <- telemetry publish
```

Direct UI->physics bypasses are intentionally avoided.

## Boot Sequence

Entry: `run/testing_ui/run_ui.py` -> `run_interactive_ui()`

1. Instantiate `SharedState`.
2. Restore last used profile/XML when present.
3. Apply persisted plot/sensor/optimization preferences.
4. Resolve XML list and lift target bounds.
5. Start `PhysicsThread`.
6. Build and run `UIManager`.

## Shared State Contract

`SharedState` is the only mutable cross-thread configuration surface.

UI-side write domains:

- execution and scene: `mode`, `xml_file`, `scenario_id`, `reset_flag`
- control selection: `controller_type`, `control_mode`, `force_command_mode`
- targets and gains: force/position/lift targets, PID/MPC parameters
- mapping limits: topology weights, output/velocity limits, XML control values
- sensor configuration: family overrides, sign mode, sync toggles
- optimization settings: algorithm, generations, populations, objective weights

Physics-side write domains:

- frame buffer + frame-ready flags
- force/tactile/torque/diagnostic histories
- runtime debug metadata (profile compatibility, plugin info, control state)
- optimization progress summaries and best-candidate history

Persistence managed by `SharedState`:

- controller profiles
- setup recipes
- plot preferences
- sensor preferences
- optimization preferences/results
- last-used XML/profile/recipe pointers

## Module Map

```text
src/robot_grasp/
    config/
        scenarios/     scenario registry + runtime binding helpers
        xml/           parser/builder/control extraction/tip injection
    robotics/
        control/       PID, MPC, intent policy, inference helpers, defaults
        sensing/       sensor families, presets, defaults, tip XML templates
        robots/        profile detection + control plugin registry
    simulator/
        pinch_task.py  MuJoCo task wrapper with sensor integration
    optimization/
        headless_runner.py  UI-compatible optimization flow without renderer
    ui/
        dashboard/     DearPyGui manager + mixin composition
        runtime/
            app.py       runtime assembly
            physics/     worker thread + mixins
            shared/      state + defaults
```

## Current Architectural Guardrails

1. Keep orchestration scripts in `run/`, reusable logic in `src/robot_grasp/`.
2. Keep scenario IDs deterministic and alias-resolution explicit.
3. Keep XML behavior consistent between path-based and string-based loading.
4. Keep controller refresh lifecycle explicit on tuning/horizon changes.
5. Keep UI/physics interactions lock-safe through `SharedState`.

## Where to Extend

- New scenario: `src/robot_grasp/config/scenarios/catalog.py`
- New robot profile or binding hints: `src/robot_grasp/robotics/robots/profiles.py`
- New sensor family: `src/robot_grasp/robotics/sensing/models.py`, `presets.py`, `defaults.py`, `tip_xml_library.py`
- New dashboard control: `src/robot_grasp/ui/dashboard/mixins/controls.py`
- New persisted runtime field: `src/robot_grasp/ui/runtime/shared/state.py`

## Regression Tests Protecting This Contract

- `src/tests/test_shared_state_controller_io.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_pinch_task_xml_paths.py`
- `src/tests/test_xml_builder.py`

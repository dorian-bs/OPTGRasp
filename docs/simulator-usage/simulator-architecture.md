---
type: guide
status: active
updated: 2026-04-05
tags: [usage, architecture, runtime]
---

# Simulator Architecture

This document is the runtime contract for OPT.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [Getting Started](./getting-started.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Optimization + Validation](./optimization-and-validation.md)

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

## Step Execution Pipeline

Per active runtime tick, the physics worker executes:

1. Snapshot mode/reset/controller state.
2. Sync scenario target and runtime configuration.
3. Collect observations and infer force bundle.
4. Advance controller (PID/MPC) on simulation-time budget.
5. Build action (scenario + control overrides + topology mapping).
6. Step MuJoCo via no-observation fast path (`step_physics(..., nstep=control_steps)`).
7. Publish telemetry sample + debug snapshot.
8. Capture frame (if renderer enabled), apply base loop sleep, then apply optimization speed pacing sleep when optimization is active.

Runtime timing quantization policy:

- `control_steps` is aligned to controller period (`round(controller_period / sim_dt)`), not fixed to a legacy 50 Hz batch.
- This keeps `mujoco_batch_dt_s` close to controller period and reduces low-scale controller lag inflation.

Optimization-mode controller policy:

- PID remains full-rate.
- MPC uses speed-scale-aware update stride (`round(scale / 4)` minimum 1), still
    scheduled in simulation time.

## Telemetry Data Path (Post Refactor)

Physics and UI now exchange plot telemetry through a bounded queue in shared
state instead of both threads mutating the same plot deques on each physics
publish tick.

- Producer: physics thread appends compact samples to `runtime_sample_queue`.
- Consumer: UI thread drains queue and materializes plot buffers.
- Queue safeguards: bounded maxlen, drop counter, reset-time clearing.

This reduces lock contention and creates a cleaner seam for future process-level
parallel evaluation workers.

## Runtime Performance Instrumentation

Physics thread publishes rolling stage-level timing summary in debug payload
(`runtime_perf`).

Tracked stages include:

- observation and force bundle assembly
- controller advance
- MuJoCo stepping
- telemetry publish
- render and sleep windows

Control/stepping diagnostics in `debug_info` include:

- `controller_update_stride`, `controller_effective_rate_hz`, `controller_last_dt_s`
- `controller_requested_period_s`, `controller_effective_period_s`, `controller_update_lag_ratio`
- `mujoco_sim_dt_s`, `mujoco_control_steps_per_batch`, `mujoco_batch_dt_s`
- `mujoco_batches_per_wall_second_est`, `mujoco_substeps_per_wall_second_est`
- `runtime_perf_compute_utilization_pct`, `runtime_perf_sleep_share_pct`
- `runtime_perf_top_stage`, `runtime_perf_top_stage_share_pct`

Use `run/architecture/profile_unified.py --suite scaling` to generate
reproducible profiling snapshots across optimization speed scales.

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
- New dashboard control: `src/robot_grasp/ui/dashboard/interaction/controls.py`
- New persisted runtime field: `src/robot_grasp/ui/runtime/shared/state.py`

## Regression Tests Protecting This Contract

- `src/tests/test_shared_state_controller_io.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_pinch_task_xml_paths.py`
- `src/tests/test_xml_builder.py`

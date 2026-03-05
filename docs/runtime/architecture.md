# Architecture

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

## Runtime Overview

Interactive execution is split into two cooperating loops:

1. UI thread (`UIManager`) reads/writes user controls.
2. Physics thread (`PhysicsThread`) advances MuJoCo and computes control outputs.
3. Shared contract (`SharedState`) synchronizes both sides.

High-level flow:

1. User selects an XML from `data/assets/`.
2. `run_ui.py` initializes `SharedState` and restores last-used profile/XML.
3. `PhysicsThread` initializes environment + sensors and enters simulation loop.
4. `UIManager` renders controls, camera, plots, and debug state.

## UI Simulation Flow (Sequence + Data Exchange)

The diagram below reflects the actual call path used by `run/benchmarks/run_ui.py`,
`src/robot_grasp/ui/dashboard/manager.py`, and `src/robot_grasp/ui/runtime/physics/thread.py`.

```mermaid
sequenceDiagram
    actor User
  participant Entry as run_ui_main
    participant S as SharedState
  participant UI as UIManager
  participant PT as PhysicsThread
    participant SC as ScenarioPlayer
  participant ENV as PinchTaskEnv_MuJoCo

  User->>Entry: run python run/benchmarks/run_ui.py
    Entry->>S: create SharedState()
    Entry->>S: load_controller(last_profile)
    Entry->>S: set xml_file / scenario_id / lift bounds / neutral commands
    Entry->>PT: PhysicsThread(state).start()
  Entry->>UI: UIManager(state, available_xmls) build and run

    PT->>PT: _wait_for_xml_selection()
    PT->>PT: init_env() + init_controllers()
    PT->>ENV: generate_active_xml(...) + PinchTaskEnv(...)
    PT->>SC: configure(scenario_id, xml_rel_path, nu)
    PT->>S: initialize tactile/torque buffers + debug_info

    loop UI frame (while DearPyGui running)
        UI->>S: read frame_ready, frame_buffer, plot_data, tactile_data, torque_data, debug_info
        UI->>UI: render texture + plots + debug panel
    end

    User->>UI: change XML / scenario / control sliders
    UI->>S: write fields under lock (setattr / direct update)
    UI->>S: set reset_flag=True (via _trigger_reset/_request_sim_reset)

    loop Physics control tick
        PT->>S: read mode/reset_flag/controller_type/scenario_id/xml_file
        alt reset_flag true
          PT->>PT: init_env, init_controllers, capture_frame
            PT->>S: reset_flag=False
        end
        PT->>SC: sample(sys_time)
        PT->>PT: sync_controller_params()
        PT->>ENV: _get_observations()
        PT->>PT: _compute_force_observation(obs)
        PT->>PT: build action (lift/xml-controls/topology/controller)
        PT->>ENV: step(action) x control_steps
        PT->>PT: capture_frame()
        PT->>S: publish frame_buffer/frame_ready
        PT->>S: append plot_data/tactile_data/torque_data + debug_info
    end
```

### Shared variables exchanged between UI and physics

- **UI writes (commands/config):**
  - `xml_file`, `scenario_id`, `gravity_scale`, `reset_flag`, `preserve_camera_on_reset`
  - `mode` (`run`/`pause`)
  - `controller_type`, `control_mode`, `force_command_mode`
  - `target_force`, `position_target`, `lift_target`, `xml_control_values`
  - PID/MPC gains and output limits (`pid_*`, `mpc_*`, `out_limit`, `max_vel`)
  - camera/free-view params (`camera_mode`, `camera_id`, `camera_azimuth`, `camera_elevation`, `camera_distance`, `camera_lookat_*`)

- **Physics writes (telemetry/render/debug):**
  - render channel: `frame_buffer`, `frame_ready`
  - timeseries channel: `plot_data`, `tactile_data`, `tactile_force_data`, `torque_data`
  - channel metadata: `tactile_channels`, `torque_channels`
  - runtime snapshot: `debug_info` (target/measured force, grip cmd, scenario, topology, compatibility)

- **Synchronization contract:**
  - both threads protect mutable shared fields with `state.lock`
  - UI is consumer of telemetry/render data and producer of user commands
  - Physics thread is consumer of commands/config and producer of telemetry/render data

## Module Ownership

### Interactive runtime

- `src/robot_grasp/ui/runtime/shared/state.py`
  - thread-safe state, persistence, and schema compatibility
- `src/robot_grasp/ui/runtime/physics/thread.py`
  - environment init, scenario sampling, control action composition, stepping, telemetry publish
- `src/robot_grasp/ui/runtime/utils/sensors.py`
  - sensor parsing, channel extraction, normalization utilities
- `src/robot_grasp/ui/runtime/utils/control.py`
  - action conversion/distribution helpers for control modes and topology

### UI

- `src/robot_grasp/ui/dashboard/manager.py`
  - UI composition root wiring dashboard mixins
- `src/robot_grasp/ui/dashboard/mixins/`
  - widget construction, callbacks, plot refresh, camera interaction, and layout responsiveness
  - XML-driven actuator sliders and per-sensor model override controls

### Control and configuration

- `src/robot_grasp/control/feedback/pid.py` — PID force controller
- `src/robot_grasp/control/feedback/mpc.py` — robust nonlinear MPC force controller
- `src/robot_grasp/control/policies/force_intent.py` — phase selection and release/pre-contact policy
- `src/robot_grasp/control/inference/topology.py` — actuator topology/direction inference
- `src/robot_grasp/control/inference/actuator_limits.py` — bounds inference
- `src/robot_grasp/control/inference/xml_controls.py` — runtime actuator schema extraction
- `src/robot_grasp/config/scenarios/registry.py` — scenario registry, aliases, labels
- `src/robot_grasp/config/scenarios/player.py` — interpolation and actuator mapping
- `src/robot_grasp/config/scenarios/signs.py` — force/sensor sign inference
- `src/robot_grasp/config/scenarios/binding.py` — robot binding inference
- `src/robot_grasp/config/robot_profiles.py` — XML signature-based defaults and profile rules

### Shared and runtime utilities

- `src/robot_grasp/shared/xml.py` — shared XML/custom numeric parsing
- `src/robot_grasp/runtime/xml_builder.py` — runtime XML generation helpers

### Validation modules

- `src/robot_grasp/validation/plotting/sensor_validation.py` — validation plots used by `run/validation/*`
- `src/robot_grasp/validation/plotting/controller_diagnostics.py` — controller/benchmark diagnostic plots
- `src/robot_grasp/validation/runners/task_runner.py` — scripted validation/optimization runner

## Integration Entrypoint

`run/benchmarks/run_ui.py` is the main orchestration script:

- discovers XML assets,
- loads previous profile/XML,
- initializes state defaults,
- starts `PhysicsThread`,
- starts `UIManager`.

Use this script first when debugging end-to-end behavior.
# Architecture

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

## Runtime Overview

Interactive execution is split into two cooperating loops:

1. UI thread (`UIManager`) reads/writes user controls.
2. Physics thread (`PhysicsThread`) advances MuJoCo and computes control outputs.
3. Shared contract (`SharedState`) synchronizes both sides.

High-level flow:

1. User selects an XML from `workspace/assets/`.
2. `tuning_ui.py` initializes `SharedState` and restores last-used profile/XML.
3. `PhysicsThread` initializes environment + sensors and enters simulation loop.
4. `UIManager` renders controls, camera, plots, and debug state.

## Module Ownership

### Interactive runtime

- `src/opt_grasp/ui/runtime/shared_state.py`
  - thread-safe state, persistence, and schema compatibility
- `src/opt_grasp/ui/runtime/physics_thread.py`
  - environment init, scenario sampling, control action composition, stepping, telemetry publish
- `src/opt_grasp/ui/runtime/sensor_utils.py`
  - sensor parsing, channel extraction, normalization utilities
- `src/opt_grasp/ui/runtime/control_utils.py`
  - action conversion/distribution helpers for control modes and topology

### UI

- `src/opt_grasp/ui/ui_manager.py`
  - widget construction, callbacks, plot refresh, camera interaction, layout responsiveness
  - XML-driven actuator sliders and per-sensor model override controls

### Control and configuration

- `src/opt_grasp/control/controllers.py` — PID + robust nonlinear MPC
- `src/opt_grasp/control/topology.py` — actuator topology/direction inference
- `src/opt_grasp/control/actuator_limits.py` — bounds inference
- `src/opt_grasp/control/xml_controls.py` — runtime actuator schema extraction
- `src/opt_grasp/config/scenarios.py` — scenario registry, aliases, interpolation, bindings
- `src/opt_grasp/config/robot_profiles.py` — XML signature-based defaults and profile rules

### Utilities

- `src/opt_grasp/utils/xml_config.py` — custom numeric parsing
- `src/opt_grasp/utils/xml_generator.py` — XML generation helpers
- `src/opt_grasp/utils/sim_runner.py` — script/runner utilities

## Integration Entrypoint

`experiments/benchmarks/tuning_ui.py` is the main orchestration script:

- discovers XML assets,
- loads previous profile/XML,
- initializes state defaults,
- starts `PhysicsThread`,
- starts `UIManager`.

Use this script first when debugging end-to-end behavior.
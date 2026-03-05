# Architecture

**Navigation:** [README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Code Reference](../reference/code_reference.md) · [Controllers](../control/controllers.md)

## 1) Architectural Rules

1. `run/*` files hold executable app entrypoint logic.
2. Domain logic stays in package modules (`control`, `sensing`, `simulation`, `robots`, etc.).
3. Entrypoint scripts should compose existing package APIs rather than duplicating domain internals.
4. UI and physics coordinate only through `SharedState`.

## 2) Runtime Model

Interactive execution has two loops:

- UI loop (`UIManager`) renders widgets and publishes user intents.
- Physics loop (`PhysicsThread`) advances MuJoCo, computes control, and publishes telemetry.
- Shared contract (`SharedState`) is the synchronized state boundary.

## 3) Boot Flow

From `python run/benchmarks/run_ui.py`:

1. Script discovers XML assets and restores persisted settings.
2. Script initializes `SharedState` defaults and inferred lift bounds.
3. Script starts `PhysicsThread`.
4. Script builds and runs `UIManager`.

## 4) Data Contract Between Threads

### UI -> Physics (commands/config)

- `xml_file`, `scenario_id`, `reset_flag`, `mode`
- Control path: `controller_type`, `control_mode`, `force_command_mode`
- Targets: `target_force`, `position_target`, `lift_target`
- Runtime controls: `xml_control_values`, PID/MPC parameters, output limits
- Camera and layout runtime settings

### Physics -> UI (telemetry/render)

- Render: `frame_buffer`, `frame_ready`
- Time series: `plot_data`, `tactile_data`, `tactile_force_data`, `torque_data`
- Channel metadata and diagnostics: `tactile_channels`, `torque_channels`, `debug_info`

All shared mutable fields are protected with `state.lock`.

## 5) Package Responsibility Map

- `ui/`: dashboard composition and runtime threads
- `control/`: controllers, intent policy, topology/inference helpers
- `sensing/`: sensor abstractions, bounds, and model resolution
- `simulation/`: MuJoCo env and active XML build logic
- `benchmarks/`: scenario registry + scenario playback
- `robots/`: profile matching and robot control plugin manifests
- `analysis/`: plotting/reporting utilities
- `design_space/`: contract definitions for optimization manifests

## 6) Extension Points

- New app/CLI script: add `run/<domain>/<name>.py` with `main()`.
- Keep reusable runtime/domain logic in `src/robot_grasp/*` modules.
- New scenario: extend `benchmarks/scenarios/registry.py` and validate in UI.
- New robot family: update `robots/profiles.py` and `robots/control_plugins.py`.
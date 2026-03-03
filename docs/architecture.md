# Architecture

**Navigation:** [Project README](../README.md) · [Docs Index](INDEX.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [New Robot Onboarding](new_robot_onboarding.md) · [LLM Handoff](llm_handoff.md)

## High-Level Runtime Flow

1. Select an XML scene from `workspace/assets/`
2. Initialize shared state via `SharedState`
3. Run the simulation/control loop in `PhysicsThread`
4. Render controls, preview, and plots in DearPyGui (`UIManager`)

## Core Module Map

### Runtime (`src/opt_grasp/ui/runtime/`)

- `shared_state.py`: thread-safe runtime contract + controller profile save/load
- `physics_thread.py`: simulation stepping + controller update orchestration
- `sensor_utils.py`: sensor extraction and scalar processing helpers
- `control_utils.py`: control-space conversion/distribution helpers

`physics_thread.py` internal layout (modularized):

- `run`: high-level loop orchestration (mode/reset/sync -> step -> publish)
- `init_env`: environment orchestration (XML parsing, sensor config, env/renderer init, camera policy)
- helper families for:
	- sensor config and bounds application,
	- action composition (force/position/lift/topology handling),
	- paused-frame refresh and scenario sync,
	- plot/debug buffer publishing,
	- physics-to-UI data synchronization.

### UI (`src/opt_grasp/ui/`)

- `ui_manager.py`: dashboard composition, callbacks, plotting updates, and UI-state synchronization

`ui_manager.py` internal layout (modularized):

- `build`: setup orchestration split into theme, texture registry, dashboard tree, and finalize steps
- `run`: frame/render loop with plotting and debug updates
- helper families for:
	- XML-driven actuator control schema/slider rebuild,
	- per-sensor model override UI controls,
	- camera interaction and responsive layout,
	- plot visibility/channel presets and debug panel updates.

### Control and Robot Modeling

- `control/controllers.py`: PID + robust nonlinear MPC implementations
- `control/topology.py`: actuator topology inference and direction logic
- `control/actuator_limits.py`: lift bounds + PID slider bounds inference
- `control/xml_controls.py`: XML actuator schema extraction used by dynamic tuning sliders
- `config/robot_profiles.py`: XML-driven defaults and sensor/layout token rules
- `config/scenarios.py`: scenario registry, aliases, interpolation, and XML-driven binding inference

### XML and utility helpers

- `utils/xml_config.py`: XML custom numeric parsing helpers
- `utils/xml_generator.py`: active XML generation for experiments
- `utils/sim_runner.py`: runner utilities used by benchmark scripts

## Entry Script Behavior

`experiments/benchmarks/tuning_ui.py`:

- Discovers XML files under assets (excluding menagerie folder)
- Restores last used profile/XML when available
- Initializes shared state defaults and bounds
- Resets startup command targets and starts in `manual_hold`
- Starts physics worker + UI event loop

Use this file as the integration point for debugging full interactive behavior.
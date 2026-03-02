# Architecture

## High-Level Runtime Flow

1. XML scene is selected from `workspace/assets/`
2. Shared state is initialized via `SharedState`
3. Simulation/control loop runs in `PhysicsThread`
4. DearPyGui layer (`UIManager`) renders controls, preview, and plots

## Core Module Map

### Runtime (`src/opt_grasp/interactive/runtime/`)

- `shared_state.py`: thread-safe runtime contract + controller profile save/load
- `physics_thread.py`: simulation stepping + controller update orchestration
- `sensor_utils.py`: sensor extraction and scalar processing helpers
- `control_utils.py`: control-space conversion/distribution helpers

### UI (`src/opt_grasp/interactive/ui/`)

- `manager.py`: dashboard composition and event wiring
- `callbacks.py`: UI callbacks and parameter update handlers
- `plots.py`: plotting primitives/refresh helpers

### Control and robot modeling

- `control/controllers.py`: PID + robust nonlinear MPC implementations
- `control/topology.py`: actuator topology inference and direction logic
- `control/actuator_limits.py`: lift bounds + PID slider bounds inference
- `config/robot_profiles.py`: XML-driven defaults and sensor/layout token rules

### XML and utility helpers

- `utils/xml_config.py`: XML custom numeric parsing helpers
- `utils/xml_generator.py`: active XML generation for experiments
- `utils/sim_runner.py`: runner utilities used by benchmark scripts

## Entry Script Behavior

`experiments/benchmarks/tuning_ui.py`:

- Discovers XML files under assets (excluding menagerie folder)
- Restores last used profile/XML when available
- Initializes shared state defaults and bounds
- Starts physics worker + UI event loop

Use this file as the integration point when debugging full interactive behavior.
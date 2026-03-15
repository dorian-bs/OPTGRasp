# Simulator Architecture

This is the practical mental model for how OPT behaves at runtime.

**Navigation:** [Home](../README.md) · [Getting Started](./getting-started.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Collaboration](./collaboration-playbook.md) · [Paper Summary](./paper-summary-hardman-2025.md) · [Graph Analysis](./reference/codebase-graph-analysis.md) · [Modularization](./reference/modularization-program.md) · [N1 Equations](./reference/n1-equation-sheet.md)

## Runtime model

Two loops cooperate:

1. UI loop (`UIManager`) for controls, display, and user intent.
2. Physics loop (`PhysicsThread`) for MuJoCo stepping, control, and telemetry.

They communicate only through thread-safe shared state.

```text
User Inputs -> UIManager -> SharedState -> PhysicsThread -> MuJoCo Env
                                  ^                           |
                                  |                           v
                          Plot/Render Data <- Telemetry Publish
```

## Boot flow (`run/testing_ui/run_ui.py`)

1. Discover XML assets and restore persisted state.
2. Build shared defaults and inferred bounds.
3. Start physics thread.
4. Start dashboard manager.

## Thread contract

UI writes:

- scenario + XML selection: `xml_file`, `scenario_id`, `reset_flag`, `mode`
- control path selection: `controller_type`, `control_mode`, `force_command_mode`
- targets: `target_force`, `position_target`, `lift_target`
- tuning knobs: PID/MPC params, output/rate limits, topology weights, XML controls

Physics writes:

- frame data and render-ready flags
- force/tactile/torque plot channels
- sensor metadata and debug diagnostics

## Code map

```text
src/robot_grasp/
├── config/
│   ├── paths.py
│   ├── scenarios/
│   │   ├── catalog.py
│   │   ├── models.py
│   │   └── runtime.py
│   └── xml/
│       ├── parser.py
│       ├── builder.py
│       ├── controls.py
│       └── tip_injection.py
├── robotics/
│   ├── control/
│   │   ├── pid.py
│   │   ├── mpc.py
│   │   ├── force_intent.py
│   │   └── inference/
│   ├── sensing/
│   │   ├── models.py
│   │   ├── factory.py
│   │   ├── presets.py
│   │   ├── utils.py
│   │   └── tip_xml_library.py
│   └── robots/
│       ├── profiles.py
│       └── control_plugins.py
├── simulator/
│   └── pinch_task.py
└── ui/
    ├── runtime/shared/state.py
    ├── runtime/physics/thread.py
    └── dashboard/manager.py

run/
├── architecture/analyze_codebase_graph.py
├── testing_ui/run_ui.py
└── model_validation/*.py
```

## Architectural guardrails

1. Keep executable orchestration in `run/*`.
2. Keep domain logic in `src/robot_grasp/*`.
3. Do not bypass shared state for UI/physics communication.
4. Keep scenario and robot-profile matching deterministic.
5. Keep XML include/path behavior consistent for both file and string loading modes.

## Where to edit

- New scenario: `src/robot_grasp/config/scenarios/catalog.py` and `src/robot_grasp/config/scenarios/runtime.py`
- New robot family: `src/robot_grasp/robotics/robots/profiles.py` and plugin mappings
- New sensor family: `src/robot_grasp/robotics/sensing/*` plus tip XML templates/injection
- Persistence schema changes: `src/robot_grasp/ui/runtime/shared/state.py`

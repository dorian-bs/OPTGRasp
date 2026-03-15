# Architecture and Code Map

**Navigation:** [Platform Guide](./01-platform-guide.md) · [Configuration, Control, and Onboarding](./03-configuration-control-and-onboarding.md) · [Sensor Modelling Roadmap](./05-sensor-modelling-roadmap.md)

## 1) Runtime Mental Model

OPT runs two cooperating loops:

1. UI loop (`UIManager`) for controls, plots, and user intents.
2. Physics loop (`PhysicsThread`) for MuJoCo stepping, control execution, and telemetry.

Both loops communicate only through thread-safe shared state.

```text
User Inputs -> UIManager -> SharedState -> PhysicsThread -> MuJoCo Env
                                  ^                           |
                                  |                           v
                          Plot/Render Data <- Telemetry Publish
```

## 2) Boot Sequence (run_ui)

From `python run/testing_ui/run_ui.py`:

1. Discover XML assets and restore persisted settings.
2. Build `SharedState` defaults and inferred bounds.
3. Start `PhysicsThread`.
4. Construct and run `UIManager`.

## 3) Contract Between Threads

### UI -> Physics

- XML/scenario control: `xml_file`, `scenario_id`, `reset_flag`, `mode`
- Controller path: `controller_type`, `control_mode`, `force_command_mode`
- Targets: `target_force`, `position_target`, `lift_target`
- Runtime knobs: XML control values, PID/MPC params, output/rate limits

### Physics -> UI

- Rendering: frame buffer and frame-ready flags
- Time-series: tactile, tactile-force, torque, and plot channels
- Diagnostics: channel metadata and debug fields

## 4) Codebase Tree (Visual)

```text
src/robot_grasp/
├── config/
│   ├── paths.py                     # Canonical repo/data path helpers
│   ├── scenarios/
│   │   ├── catalog.py               # Scenario definitions and aliases
│   │   ├── models.py                # Scenario dataclasses/contracts
│   │   └── runtime.py               # Runtime scenario interpolation helpers
│   └── xml/
│       ├── parser.py                # Include-aware XML parser + token extraction
│       ├── builder.py               # Runtime active XML assembly + includes
│       ├── controls.py              # XML control extraction and bounds
│       └── tip_injection.py         # Family tip XML parameter injection
├── robotics/
│   ├── control/
│   │   ├── pid.py                   # PID controller
│   │   ├── mpc.py                   # Robust grasp MPC
│   │   ├── force_intent.py          # Contact phase intent shaping
│   │   └── inference/               # Topology and actuator limit inference
│   ├── sensing/
│   │   ├── models.py                # Sensor family processors
│   │   ├── factory.py               # Sensor processor construction + context
│   │   ├── presets.py               # Preset/default sensor model selection
│   │   ├── utils.py                 # XML sensor extraction + channel bounds
│   │   └── tip_xml_library.py       # Family tip XML templates and parameter injection
│   └── robots/
│       ├── profiles.py              # Profile matching and defaults
│       └── control_plugins.py       # Declarative robot control plugins
├── simulator/
│   └── pinch_task.py                # MuJoCo pinch-task environment wrapper
├── ui/
│   ├── runtime/shared/state.py      # SharedState persistence + synchronization
│   ├── runtime/physics/thread.py    # Physics loop worker
│   └── dashboard/manager.py         # UI composition root
└── plotting/
    └── sensor_validation.py         # Validation plotting utilities

run/
├── architecture/analyze_codebase_graph.py  # Architecture analysis entrypoint
├── testing_ui/run_ui.py             # Main interactive entrypoint
└── model_validation/*.py            # Model validation script entrypoints
```

## 5) Architectural Rules To Preserve

1. Keep executable orchestration in `run/*` scripts.
2. Keep domain logic in `src/robot_grasp/*`.
3. Do not bypass `SharedState` for UI/physics communication.
4. Keep scenario and robot-profile contracts deterministic.
5. Keep XML include/path handling consistent across file and string loading modes.

## 6) Where To Edit For Common Changes

- Add a new scenario: update `config/scenarios/catalog.py` and runtime helpers in `config/scenarios/runtime.py`.
- Add a new robot family: extend `robotics/robots/profiles.py` and control plugin hints.
- Add a new sensor model family: update `robotics/sensing` and XML tip injection/template handling.
- Change persistence keys: update shared state schema handling and migration behavior.

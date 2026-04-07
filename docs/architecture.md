# Architecture

OPT runs two long-lived threads that communicate through one shared state object.

## Runtime Topology

```text
UI widgets -> UIManager -> SharedState -> PhysicsThread -> MuJoCo env
                                              ^               |
                                              |               v
                           plot/render buffers <- telemetry publish
```

Direct UI-to-physics bypasses are intentionally avoided.

## Step Execution Pipeline

Per active runtime tick the physics worker executes:

1. Snapshot mode, reset flags, controller state.
2. Sync scenario target and runtime configuration.
3. Collect observations and infer force bundle.
4. Advance controller (PID/MPC) on simulation-time budget.
5. Build action (scenario + control overrides + topology mapping).
6. Step MuJoCo via fast path (`step_physics(..., nstep=control_steps)`).
7. Publish telemetry sample + debug snapshot.
8. Capture frame (if renderer enabled), apply loop sleep and optimization pacing.

### Timing quantization

`control_steps` is aligned to the controller period (`round(controller_period / sim_dt)`), not a legacy fixed batch. This keeps `mujoco_batch_dt_s` close to controller cadence and reduces lag inflation.

### Optimization-mode cadence

PID remains full-rate. MPC uses a speed-scale-aware stride (`round(scale / 4)`, minimum 1), still scheduled in simulation time.

## Telemetry Transport

Physics and UI exchange telemetry through a bounded queue instead of both threads mutating the same deques.

- **Producer:** physics thread appends compact samples to `runtime_sample_queue`.
- **Consumer:** UI thread drains queue and materializes plot buffers.
- **Safeguards:** bounded maxlen, drop counter, reset-time clearing.

## SharedState Contract

`SharedState` is the only mutable cross-thread configuration surface.

**UI-side writes:** execution mode, XML/scenario selection, controller type/gains/limits, sensor overrides, topology weights, optimization settings.

**Physics-side writes:** frame buffers, force/tactile/torque histories, runtime debug metadata, optimization progress, telemetry queues.

**Persistence:** controller profiles, setup recipes, plot/sensor/optimization preferences, last-used pointers. Schema versions are explicit and must change when payload semantics change.

### Extension rules

To add a new runtime field:

1. Add default in `ui.runtime.shared.defaults` (or `ui.runtime.shared.constants` for fixed values).
2. Initialize in `SharedState`.
3. Wire the UI and/or physics owner explicitly.
4. Update `ui.runtime.shared.persistence.PersistenceService` save/load if durable.
5. Bump schema version when serialized meaning changes.

Put data in `SharedState` only if it is genuinely cross-thread or genuinely persisted. DearPyGui item APIs belong on the UI side only.

## Simulator Environment

### Build flow

1. `build_active_xml` injects sensor config and material params into runtime XML.
2. `build_active_sensor_config` selects active tactile/torque channels from XML + runtime settings.
3. `PinchTaskEnv` loads XML, builds sensor processors via `build_sensor_processor`, caches models by content hash.
4. `PhysicsThreadEnvMixin` aligns environment with runtime session (clears buffers, infers signs/topology, sets camera).

### Guardrails

- Preserve XML string and XML path loading equivalence.
- Keep sensor processor construction order stable across resets.
- Keep strict sensor validation in optimization/headless flows.

## Configuration and Scenarios

### Path resolution

`robot_grasp.config.paths` defines canonical absolute locations: root, assets, sensor models, plots, persistence, optimization results. Intentionally small since everything depends on it. Directory creation is deferred to `ensure_dirs()` (no import-time mkdir).

### Scenario registry

`robot_grasp.config.scenarios.catalog` owns scenario definitions: `manual_hold`, `lift_cycle`, `squeeze_hold`, `grip_pulses`, `interaction_stress_long`. Each carries a stable ID, keyframes, optional force-target schedules, and optional camera overrides. Scenario data is externalized to `data/scenarios/*.json`.

### XML configuration

`robot_grasp.config.xml.*` handles parsing and building. Control extraction moved to `robotics.control.inference.actuator_controls` and fingertip injection moved to `robotics.sensing.xml_injection`.

## Defaults Surface

Three domain modules expose grouped defaults and helpers:

| Module | Key groups |
|--------|-----------|
| `control.defaults` | `CONTROLLER_CATALOG`, `PID_DEFAULTS/BOUNDS`, `MPC_DEFAULTS/BOUNDS`, `FORCE_INTENT_DEFAULTS` |
| `sensing.defaults` | `SENSOR_FAMILY_DEFAULTS`, `TIP_GEOMETRY_DEFAULTS`, `ANALYTICAL_SENSOR_DEFAULTS`, `SURROGATE_SENSOR_DEFAULTS` |
| `sensing.constants` | Physical constants shared across sensor families |
| `sensing.calibration` | Calibration data and correction factors |
| `ui.runtime.shared.defaults` | `RUNTIME_DEFAULTS`, `PLOT_DEFAULTS`, `OPTIMIZATION_DEFAULTS`, `CAMERA_DEFAULTS` |
| `ui.runtime.shared.constants` | Shared UI/runtime constant values |
| `optimization.core.defaults` | Optimization algorithm defaults and bounds |

Each provides `export_defaults()` for deep-copied snapshots and domain-specific helpers.

## Boot Sequence

Entry: `run/testing_ui/run_ui.py` -> `run_interactive_ui()`

1. Instantiate `SharedState`.
2. Restore last used profile/XML.
3. Apply persisted preferences.
4. Resolve XML list and lift target bounds.
5. Start `PhysicsThread`.
6. Build and run `UIManager`.

## Module Map

```text
src/robot_grasp/
    config/
        scenarios/     scenario registry + runtime binding
        xml/           parser, builder
    robotics/
        control/
            inference/     actuator controls, limits, topology
            base.py        ControllerBase ABC
            pid.py         PID tracking
            mpc.py         MPC tracking (CasADi QP)
            force_intent.py  shared phase/command-shaping
            defaults.py    bounds and catalog
        sensing/
            models.py          sensor model implementations
            factory.py         build_sensor_processor canonicalization
            presets.py         tip/material presets
            defaults.py        default configs and bounds
            constants.py       physical constants
            calibration.py     calibration data
            geometry.py        sensor geometry
            sign_inference.py  force sign detection
            xml_injection.py   fingertip XML injection (from config/xml/)
        robots/        profile detection, control plugins
    simulator/
        pinch_task.py       MuJoCo wrapper with sensor integration
        contact_analysis.py ContactAnalyzer
    optimization/
        core/
            engine.py      optimization engine
            evolution.py   CMA-ES candidate mechanics
            fitness.py     fitness evaluation
            defaults.py    algorithm defaults
        variables/     variable registry
        headless_runner.py  headless batch execution
    ui/
        dashboard/
            protocols.py   dashboard protocol definitions
            manager.py     UIManager entry point
            helpers/       bounds, normalization, mapping
            interaction/   layout, controls, camera, runtime
            analysis/      plotting, optimization, persistence
        runtime/
            app.py         runtime assembly
            physics/
                protocols.py   physics protocol definitions
                thread.py      main thread class
                mixins/        loop, env, control_lifecycle, sensor, actuation, bootstrap
            shared/
                state.py       SharedState
                defaults.py    runtime/plot/optimization/camera defaults
                constants.py   shared constant values
                persistence.py PersistenceService
```

## Runtime Performance Instrumentation

Physics thread publishes rolling stage-level timing through `debug_info`:

- `controller_update_stride`, `controller_effective_rate_hz`, `controller_last_dt_s`
- `mujoco_sim_dt_s`, `mujoco_control_steps_per_batch`, `mujoco_batch_dt_s`
- `runtime_perf_compute_utilization_pct`, `runtime_perf_top_stage`

Use `run/architecture/profile_unified.py --suite scaling` for reproducible profiling.

## Extension Points

| Task | Location |
|------|----------|
| New scenario | `config/scenarios/catalog.py` + `data/scenarios/<id>.json` |
| New robot profile | `robotics/robots/profiles.py` |
| New sensor family | `robotics/sensing/models.py`, `presets.py`, `defaults.py`, `constants.py`, `calibration.py`, `geometry.py`, `tip_xml_library.py` |
| New controller | Subclass `robotics/control/base.py` ControllerBase ABC |
| New dashboard control | `ui/dashboard/interaction/controls.py` |
| New persisted field | `ui/runtime/shared/state.py` + `ui/runtime/shared/persistence.py` |

## Dependency Rules

Layered imports enforce unidirectional dependencies. These rules apply to
module-level (top-of-file) imports only; lazy imports inside functions are
permitted with an inline justification comment.

| Layer | Must NOT import from (at module level) |
|-------|----------------------------------------|
| `config/` | `robotics/`, `simulator/`, `optimization/`, `ui/` |
| `robotics/` | `simulator/`, `optimization/`, `ui/` |
| `simulator/` | `optimization/`, `ui/` |
| `optimization/` | `ui/` |

These constraints are enforced by `src/tests/test_layer_constraints.py`.

## Architectural Invariants

1. Orchestration scripts in `run/`, reusable logic in `src/robot_grasp/`.
2. Scenario IDs deterministic, alias-resolution explicit.
3. XML behavior consistent between path-based and string-based loading.
4. Controller refresh lifecycle explicit on tuning/horizon changes.
5. UI/physics interactions lock-safe through `SharedState`.

## Key Tests

- `test_shared_state_controller_io.py` - cross-thread state contract
- `test_physics_thread_gripper_mapping.py` - topology and actuation
- `test_pinch_task_xml_paths.py` - XML loading equivalence
- `test_xml_builder.py` - XML construction
- `test_runtime_sample_queue.py` - telemetry transport
- `test_controller_lifecycle_mpc_horizon_refresh.py` - lifecycle contract

---
type: doc
status: active
updated: 2026-04-09
tags: [architecture, modules, dependencies, configuration]
---

> **Nav:** [Home](../index.md) / [Design](.)
>
> [Runtime](runtime-architecture.md) | **Module Map** | [Control](control-system.md) | [Sensors](sensor-modeling.md) | [UI](ui-subsystem.md) | [Optimization](optimization-engine.md)

# Module Map

Package layout, defaults surface, extension points, and dependency rules.

## Project Layout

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
            mpc.py         MPC tracking (CasADi QP, compiled fast-path via ca.conic)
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
            analysis/      plotting, optimization, persistence, orchestration, workers, headless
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

## Configuration and Scenarios

### Path resolution

`robot_grasp.config.paths` defines canonical absolute locations: root, assets, sensor models, plots, persistence, optimization results. Intentionally small since everything depends on it. Directory creation is deferred to `ensure_dirs()` (no import-time mkdir).

### Scenario registry

`robot_grasp.config.scenarios.catalog` owns scenario definitions: `manual_hold`, `lift_cycle`, `squeeze_hold`, `grip_pulses`, `interaction_stress_long`. Each carries a stable ID, keyframes, optional force-target schedules, and optional camera overrides. Scenario data is externalized to `data/scenarios/*.json`.

### XML configuration

`robot_grasp.config.xml.*` handles parsing and building. Control extraction moved to `robotics.control.inference.actuator_controls` and fingertip injection moved to `robotics.sensing.xml_injection`.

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

## See Also

> See [Runtime Architecture](runtime-architecture.md) for threading and step pipeline.
> See [Parameter Ranges](../reference/parameter-ranges.md) for tunable parameter reference.
> See [Test Commands](../testing/test-commands.md) for domain-specific validation commands.

# Code Reference

**Navigation:** [README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Docs Maintenance](../process/docs_maintenance.md)

This page is the concise file/class/function reference for the active architecture.

## 1) Entrypoints

### Script entrypoints (`run/`)

- `run/benchmarks/run_ui.py`
  - `discover_xmls()`: returns sorted XML list from assets tree.
  - `main()`: bootstraps shared state, physics thread, and UI manager.
- `run/benchmarks/bench_lift.py`
  - `main()`: convenience launcher for bench-lift setup in UI.
- `run/validation/ramp_sensor_validation.py`
  - `main()`: ramp-profile validation script.
- `run/validation/empirical_sensor_validation.py`
  - `main()`: empirical replay validation script.
- `run/validation/compare_reg_method.py`
  - `main()`: regression-method comparison script.

## 2) Runtime Core

### `ui/runtime/shared/state.py`

- `SharedState`: thread-safe state contract between UI and physics loops.
- Owns persistence load/save and schema compatibility behavior.

### `ui/runtime/physics/thread.py`

- `PhysicsThread`: simulation loop worker thread.
- Coordinates environment init, controller execution, sensor publishing, frame rendering.

### `ui/dashboard/manager.py`

- `UIManager`: dashboard composition root.
- Integrates lifecycle, controls, camera, plotting, persistence, and runtime mixins.

## 3) Control Layer

### `control/feedback/pid.py`

- `PIDController`: bounded force controller with anti-windup and rate limiting behavior.

### `control/feedback/mpc.py`

- `RobustGraspMPC`: nonlinear MPC-based force controller with bounded fallback behavior.

### `control/policies/force_intent.py`

- Intent policy helpers for pre-contact/contact/release shaping.

### `control/inference/topology.py`

- `BilateralTopology`, `SingleActuatorTopology`, `MultiActuatorTopology`.
- `infer_gripper_topology(...)`: infers actuator grouping/sign for command distribution.

### `control/inference/xml_controls.py`

- `infer_runtime_actuator_controls(...)`: produces runtime actuator slider/control specs from XML.

### `control/inference/actuator_limits.py`

- Helpers for lift-target and actuator bound inference from XML/control metadata.

## 4) Robot and Scenario Layer

### `robots/profiles.py`

- `RobotProfile`, `BindingSpec`, `SensorLayout`, `SensorTokenRules`.
- Resolves robot profile from XML signature and provides defaults.

### `robots/control_plugins.py`

- Declarative robot plugin manifests used for control/sensor token selection.

### `benchmarks/scenarios/registry.py`

- Scenario definitions, aliases, and default scenario selection behavior.

### `benchmarks/scenarios/player.py`

- Scenario interpolation and runtime command channel sampling.

## 5) Sensing and Simulation

### `sensing/models.py`

- `BaseSensor`, `IdealSensor`, `ModeledDataSensor`.
- `ModeledDataSensor` maps ideal force to modeled sensor outputs from empirical data.

### `sensing/utils.py`

- Sensor model option discovery, XML sensor extraction, channel and bounds utilities.

### `simulation/xml_builder.py`

- Runtime active XML assembly and include-resolution helpers.

### `core/xml.py`

- XML asset location and `<custom><numeric>` parsing utilities.

## 6) Design-Space and Optimization

### `design_space/contracts.py`

- `DesignSpaceContract`, `DesignManifest`, and validation helpers.
- Establishes schema for morphology/sensing search spaces.

### `evaluation/`, `optimization/`, `experiments/`

- Evaluation objective interfaces, optimizer abstractions, and run registry mechanisms.

## 7) Analysis and Outputs

### `analysis/plotting/sensor_validation.py`

- Plot routines for validation scripts.

### Output paths

- Plot/report outputs: `data/plots/`
- Sensor datasets: `data/sensor_models/sensor_data/`
- XML assets: `data/assets/`

## 8) Documentation Ownership

- Runtime architecture changes: update `docs/runtime/architecture.md`
- Control behavior changes: update `docs/control/controllers.md`
- Schema/persistence changes: update `docs/configuration/configuration.md`
- File/class/function role changes: update this file

## 9) Literature Context

- Fingertip benchmarking paper digest for future LLM sessions: `docs/reference/fingertip_benchmark_paper_2025_summary.md`

## 10) Implementation Context

- Fingertip benchmarking code-purpose digest for future LLM sessions: `docs/reference/fingertip_benchmark_implementation_summary.md`

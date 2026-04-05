---
type: reference
domain: platform
status: active
updated: 2026-04-05
tags: [platform, config, scenarios, xml, determinism]
---

# Configuration and Scenario Setup

## Related

- [Domain References](../domains-index.md)
- [Simulator Architecture](../../../simulator-usage/simulator-architecture.md)
- [Control and Robot Onboarding](../../../simulator-usage/control-and-robot-onboarding.md)
- [App Development Code Map](../../60_code-map/app-development-code-map.md)

## Why This Note Exists

The configuration layer defines the deterministic inputs that the rest of the simulator trusts: repository paths, XML loading rules, scenario identifiers, scenario trajectories, and scenario-linked defaults such as camera presets and force-target schedules.

If this layer becomes loose, the rest of the codebase starts drifting into path-specific behavior, hidden alias rules, or inconsistent reset behavior.

## Primary Modules

- `robot_grasp.config.paths`
- `robot_grasp.config.runtime_logging`
- `robot_grasp.config.scenarios.catalog`
- `robot_grasp.config.scenarios.models`
- `robot_grasp.config.scenarios.runtime`
- `robot_grasp.config.xml.*`

## Core Flow

### 1. Path and asset resolution

`robot_grasp.config.paths` defines the canonical absolute locations for:

- repository root
- `data/assets` XML assets
- `data/sensor_models` calibration and surrogate data
- `data/plots` runtime and validation outputs
- controller profile persistence under `src/robot_grasp/robotics/control/control_profiles`

This module is intentionally small because many entrypoints depend on it indirectly through runtime, optimization, XML parsing, and logging.

### 2. Scenario registry and selection

`robot_grasp.config.scenarios.catalog` owns the canonical scenario definitions used by runtime and optimization.

Current stable scenarios include:

- `manual_hold`
- `lift_cycle`
- `squeeze_hold`
- `grip_pulses`
- `interaction_stress_long`

Each scenario definition carries:

- a stable `scenario_id`
- a UI `label`
- ordered control channels
- time/value keyframes
- optional target-force schedules
- optional default camera overrides

### 3. Runtime scenario binding

`robot_grasp.config.scenarios.runtime` bridges the registry to the active XML and actuator layout. It is responsible for:

- binding semantic scenario channels to actuator indices
- inferring gripper force direction
- inferring per-sensor force signs
- driving `ScenarioPlayer` during the physics loop

### 4. XML configuration surface

The XML helpers under `robot_grasp.config.xml` are the canonical place for:

- parsing MuJoCo XML assets and includes
- building runtime-ready XML variants
- extracting control and custom numeric metadata
- injecting fingertip and object material parameters

This is the bridge between authored XML assets and the runtime environment that `PinchTaskEnv` actually loads.

## Usage and Extension Guidance

### Add a new scenario

Add it in `robot_grasp.config.scenarios.catalog` with:

- a canonical `scenario_id`
- time/value keyframes with deterministic ordering
- a force-target schedule if controller benchmarking depends on it
- a default camera only when the default robot-profile camera is not sufficient

Then verify that runtime and optimization can both consume it without alias-specific handling.

### Add XML-specific behavior hints

Prefer explicit XML naming and profile detection first.

Use custom numerics only when heuristics are genuinely ambiguous, for example:

- force sign overrides
- sensor sign overrides
- topology or binding hints

### Use defaults from the right layer

- Use `config.paths` for repository locations.
- Use scenario catalog/runtime helpers for scenario and binding behavior.
- Use XML builders/parsers for model mutation and extraction.
- Do not hide cross-layer fallback logic in UI or controller code when the contract belongs here.

## Guardrails

- Keep path constants absolute and rooted at the repository root.
- Keep canonical scenario identifiers explicit. Legacy aliases may exist, but new code should use canonical IDs directly.
- Preserve XML path-based and XML string-based loading equivalence.
- Keep scenario order and scenario-target synchronization deterministic under fixed inputs.
- Prefer explicit configuration contracts over silent coercion or convenience shims.

## Primary Tests

- `src/tests/test_defaults_modules.py`
- `src/tests/test_scenario_registry.py`
- `src/tests/test_scenario_force_target_sync.py`
- `src/tests/test_optimization_scenario_sampling.py`
- `src/tests/test_pinch_task_xml_paths.py`
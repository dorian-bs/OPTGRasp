---
type: reference
domain: platform
status: active
updated: 2026-04-05
tags: [platform, simulator, mujoco, env, sensors]
---

# Simulator Environment

## Related

- [Domain References](../domains-index.md)
- [Simulator Architecture](../../../simulator-usage/simulator-architecture.md)
- [Sensor Families and Calibration Pipeline](../sensing/sensor-families-calibration-pipeline.md)
- [Physics Loop Determinism](../runtime/physics-loop-determinism.md)

## Why This Note Exists

The simulator environment layer is where authored XML, sensor-family configuration, and runtime reset behavior are turned into a live MuJoCo model and data object. This layer is the boundary between configuration and execution.

When developers change environment creation casually, they tend to break one of three things first: XML include handling, sensor processor construction, or reset-time consistency.

## Primary Modules

- `robot_grasp.simulator.pinch_task`
- `robot_grasp.ui.runtime.physics.mixins.env`
- `robot_grasp.ui.runtime.physics.sensor_config`
- `robot_grasp.config.xml.builder`

## Core Flow

### 1. Build the active XML

`robot_grasp.config.xml.builder.build_active_xml` prepares the runtime XML by injecting the active sensor configuration and object material parameters.

This is where high-level runtime settings become a concrete MuJoCo model description.

### 2. Resolve the active sensor configuration

`robot_grasp.ui.runtime.physics.sensor_config.build_active_sensor_config` selects the active tactile and torque channels from the authored XML and current runtime settings.

This stage determines:

- which sensors are active
- which sensor models are routed to them
- whether saturation limits are enabled
- whether include-aware path loading must be preserved

### 3. Instantiate `PinchTaskEnv`

`robot_grasp.simulator.pinch_task.PinchTaskEnv` is the live MuJoCo adapter.

Its responsibilities include:

- loading XML by path or by XML string
- resolving relative asset paths when XML is loaded from a string
- constructing one sensor processor per active channel through `build_sensor_processor`
- caching sensor metadata and contact context
- keeping reset and step behavior explicit

### 4. Refresh runtime-side environment state

`PhysicsThreadEnvMixin` then aligns the active environment with the runtime session by:

- clearing plot buffers and runtime sample queues
- rebuilding tactile and torque channel buffers
- inferring sensor and gripper force signs
- inferring gripper topology
- applying default or scenario-specific camera settings

## Usage and Extension Guidance

### Change XML loading behavior

Change it in the config/XML or environment layer, not in ad hoc runtime helpers.

The intended split is:

- XML structure and mutation in `robot_grasp.config.xml.*`
- environment instantiation in `PinchTaskEnv`
- runtime reset synchronization in `PhysicsThreadEnvMixin`

### Change sensor routing or sensor strictness

Change the active sensor configuration path and factory layer, not the MuJoCo stepping loop.

Optimization and headless flows intentionally enable stricter sensor-model handling than casual UI runs. That behavior belongs to environment setup because it is part of environment validity, not controller behavior.

### Change object or fingertip physical defaults

Treat those as XML/material injection changes first. The environment layer should consume prepared parameters, not invent them.

## Guardrails

- Preserve XML string and XML path loading equivalence.
- Keep sensor processor construction order stable across resets.
- Keep strict sensor validation explicit in optimization and headless flows.
- Do not let reset-time buffer clearing and sign inference drift away from environment reloads.
- Keep soft-touch and modeled-sensor detection explicit and observable.

## Primary Tests

- `src/tests/test_pinch_task_xml_paths.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_runtime_sample_queue.py`
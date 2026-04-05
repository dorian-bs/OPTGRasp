---
type: code-map-module
module: robot_grasp.ui.runtime.physics.thread
source_path: src/robot_grasp/ui/runtime/physics/thread.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.757576
instability: 0.909091
in_cycle: 0
intent_source: module
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.thread

- Source file: `src/robot_grasp/ui/runtime/physics/thread.py`
- In degree: 1
- Out degree: 10
- Hotspot score: 0.757576
- Instability: 0.909091

## Module Intent

- Role: Primary runtime execution loop
- Why this module exists: Owns the high-frequency closed loop that couples sensing, control, stepping, and telemetry under real-time constraints.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: module (robot_grasp.ui.runtime.physics.thread)

### LLM Guardrails

- Treat controller cadence, control-step quantization, and reset behavior as hard invariants.
- Any throughput optimization must preserve force-control semantics before improving speed.
- Avoid introducing hidden sleeps that throttle compute-bound runs.

### Primary Tests

- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_optimization_runtime_speed_scale.py
- src/tests/test_runtime_sample_queue.py

## Imports

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 6; imports 1; calls 5; symbols: canonical_optimization_fidelity_profile;canonical_input_filter_method)
- [robot_grasp.robotics.robots.control_plugins](robot_grasp__robotics__robots__control_plugins.md) (weight 2; imports 1; calls 1; symbols: resolve_robot_control_plugin)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: infer_sensor_layout)
- [robot_grasp.ui.runtime.physics.mixins.actuation](robot_grasp__ui__runtime__physics__mixins__actuation.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.bootstrap](robot_grasp__ui__runtime__physics__mixins__bootstrap.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.loop](robot_grasp__ui__runtime__physics__mixins__loop.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.sensor](robot_grasp__ui__runtime__physics__mixins__sensor.md) (weight 1; imports 1; calls 0)

## Imported By

- None

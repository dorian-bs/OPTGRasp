---
type: code-map-module
module: robot_grasp.ui.runtime.physics.mixins.sensor
source_path: src/robot_grasp/ui/runtime/physics/mixins/sensor.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.197294
instability: 0.666667
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.mixins.sensor

- Source file: `src/robot_grasp/ui/runtime/physics/mixins/sensor.py`
- In degree: 2
- Out degree: 4
- Hotspot score: 0.197294
- Instability: 0.666667

## Module Intent

- Role: Real-time physics orchestration
- Why this module exists: Coordinates observation, control, stepping, render pacing, and telemetry publishing.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: namespace (robot_grasp.ui.runtime.physics.*)

### LLM Guardrails

- Do not violate controller cadence or control-step quantization invariants.
- Preserve deterministic reset and warmup behavior.

### Primary Tests

- src/tests/test_physics_thread_gripper_mapping.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py

## Imports

- [robot_grasp.robotics.sensing.utils](robot_grasp__robotics__sensing__utils.md) (weight 2; imports 1; calls 1; symbols: obs_scalar)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 2; imports 1; calls 1; symbols: canonical_input_filter_method)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 2; imports 0; calls 2; symbols: infer_sensor_family)

## Imported By

- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 1; imports 1; calls 0)

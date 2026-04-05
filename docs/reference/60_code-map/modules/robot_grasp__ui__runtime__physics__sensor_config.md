---
type: code-map-module
module: robot_grasp.ui.runtime.physics.sensor_config
source_path: src/robot_grasp/ui/runtime/physics/sensor_config.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.185667
instability: 0.800000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.sensor_config

- Source file: `src/robot_grasp/ui/runtime/physics/sensor_config.py`
- In degree: 1
- Out degree: 4
- Hotspot score: 0.185667
- Instability: 0.800000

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

- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 7; imports 1; calls 6; symbols: default_sensor_config_entry;canonical_tip_body_type;default_processor_for_model)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: infer_sensor_layout)
- [robot_grasp.robotics.sensing.presets](robot_grasp__robotics__sensing__presets.md) (weight 2; imports 1; calls 1; symbols: auto_sensor_overrides_for_xml)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 2; imports 1; calls 1; symbols: build_active_sensor_config)

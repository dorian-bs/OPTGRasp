---
type: code-map-module
module: robot_grasp.ui.runtime.physics.mixins.env
source_path: src/robot_grasp/ui/runtime/physics/mixins/env.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.445706
instability: 0.833333
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.mixins.env

- Source file: `src/robot_grasp/ui/runtime/physics/mixins/env.py`
- In degree: 2
- Out degree: 10
- Hotspot score: 0.445706
- Instability: 0.833333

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

- [robot_grasp.robotics.sensing.utils](robot_grasp__robotics__sensing__utils.md) (weight 6; imports 3; calls 3; symbols: available_sensor_names_from_xml;sensor_measurement_bounds;sensor_force_bounds)
- [robot_grasp.simulator.pinch_task](robot_grasp__simulator__pinch_task.md) (weight 5; imports 2; calls 3; symbols: PinchTaskEnv;clear_model_cache)
- [robot_grasp.config.xml.builder](robot_grasp__config__xml__builder.md) (weight 4; imports 2; calls 2; symbols: clear_xml_cache;build_active_xml)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 3; imports 1; calls 2; symbols: canonical_object_material_preset;object_material_preset_params)
- [robot_grasp.robotics.control.inference.topology](robot_grasp__robotics__control__inference__topology.md) (weight 2; imports 1; calls 1; symbols: infer_gripper_topology)
- [robot_grasp.robotics.sensing.factory](robot_grasp__robotics__sensing__factory.md) (weight 2; imports 1; calls 1; symbols: SensorProcessorCache)
- [robot_grasp.ui.runtime.physics.sensor_config](robot_grasp__ui__runtime__physics__sensor_config.md) (weight 2; imports 1; calls 1; symbols: build_active_sensor_config)
- [robot_grasp.ui.runtime.shared.camera](robot_grasp__ui__runtime__shared__camera.md) (weight 2; imports 1; calls 1; symbols: apply_camera_config_to_state)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 1; imports 1; calls 0)

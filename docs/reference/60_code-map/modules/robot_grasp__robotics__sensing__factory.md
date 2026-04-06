---
type: code-map-module
module: robot_grasp.robotics.sensing.factory
source_path: src/robot_grasp/robotics/sensing/factory.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.165495
instability: 0.600000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.sensing.factory

- Source file: `src/robot_grasp/robotics/sensing/factory.py`
- In degree: 2
- Out degree: 3
- Hotspot score: 0.165495
- Instability: 0.600000

## Module Intent

- Role: Sensor-family realism and calibration
- Why this module exists: Implements empirically grounded tactile sensing families used for sim-to-real transfer quality.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: namespace (robot_grasp.robotics.sensing.*)

### LLM Guardrails

- Prioritize empirically grounded behavior over idealized shortcuts.
- Keep fallback-to-ideal behavior explicit and observable.

### Primary Tests

- src/tests/test_sensor_families.py
- src/tests/test_sensor_model_fallbacks.py

## Imports

- [robot_grasp.robotics.sensing.models](robot_grasp__robotics__sensing__models.md) (weight 9; imports 4; calls 5; symbols: IdealSensor;AnalyticalPneumaticSensor;SurrogateSensor;PassiveMechanicalSensor)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 5; imports 0; calls 5; symbols: canonical_sensor_model_name;infer_sensor_family)

## Imported By

- [robot_grasp.simulator.pinch_task](robot_grasp__simulator__pinch_task.md) (weight 2; imports 1; calls 1; symbols: build_sensor_processor)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 2; imports 1; calls 1; symbols: SensorProcessorCache)

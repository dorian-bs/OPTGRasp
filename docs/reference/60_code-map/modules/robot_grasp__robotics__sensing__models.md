---
type: code-map-module
module: robot_grasp.robotics.sensing.models
source_path: src/robot_grasp/robotics/sensing/models.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.079167
instability: 0.500000
in_cycle: 0
intent_source: module
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.sensing.models

- Source file: `src/robot_grasp/robotics/sensing/models.py`
- In degree: 1
- Out degree: 1
- Hotspot score: 0.079167
- Instability: 0.500000

## Module Intent

- Role: Sensor physics and surrogate model implementations
- Why this module exists: Implements the core modeled sensing behavior that determines realism of force/ADC inference.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: module (robot_grasp.robotics.sensing.models)

### LLM Guardrails

- Keep modeled behavior grounded in measured calibration characteristics.
- Do not silently widen output bounds or remove saturation guards.

### Primary Tests

- src/tests/test_sensor_noise_component_canonical_persistence.py
- src/tests/test_sensor_saturation_toggle_factory_wiring.py

## Imports

- None

## Imported By

- [robot_grasp.robotics.sensing.factory](robot_grasp__robotics__sensing__factory.md) (weight 9; imports 4; calls 5; symbols: IdealSensor;AnalyticalPneumaticSensor;SurrogateSensor;PassiveMechanicalSensor)

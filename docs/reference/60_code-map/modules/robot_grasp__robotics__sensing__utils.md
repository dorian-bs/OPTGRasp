---
type: code-map-module
module: robot_grasp.robotics.sensing.utils
source_path: src/robot_grasp/robotics/sensing/utils.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.079411
instability: 0.200000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.sensing.utils

- Source file: `src/robot_grasp/robotics/sensing/utils.py`
- In degree: 4
- Out degree: 1
- Hotspot score: 0.079411
- Instability: 0.200000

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

- None

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 6; imports 3; calls 3; symbols: available_sensor_names_from_xml;sensor_measurement_bounds;sensor_force_bounds)
- [robot_grasp.ui.runtime.physics.mixins.loop](robot_grasp__ui__runtime__physics__mixins__loop.md) (weight 5; imports 2; calls 3; symbols: obs_scalar;torque_scalar)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 4; imports 2; calls 2; symbols: list_sensor_model_options;available_sensor_names_from_xml)
- [robot_grasp.ui.runtime.physics.mixins.sensor](robot_grasp__ui__runtime__physics__mixins__sensor.md) (weight 2; imports 1; calls 1; symbols: obs_scalar)

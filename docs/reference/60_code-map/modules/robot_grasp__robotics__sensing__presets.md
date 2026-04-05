---
type: code-map-module
module: robot_grasp.robotics.sensing.presets
source_path: src/robot_grasp/robotics/sensing/presets.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.148167
instability: 0.600000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.sensing.presets

- Source file: `src/robot_grasp/robotics/sensing/presets.py`
- In degree: 2
- Out degree: 3
- Hotspot score: 0.148167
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

- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 4; imports 0; calls 4; symbols: default_sensor_config_entry;canonical_sensor_model_name;default_tip_material_profile_for_family)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: infer_sensor_layout)

## Imported By

- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 2; imports 1; calls 1; symbols: auto_sensor_overrides_for_xml)
- [robot_grasp.ui.runtime.physics.sensor_config](robot_grasp__ui__runtime__physics__sensor_config.md) (weight 2; imports 1; calls 1; symbols: auto_sensor_overrides_for_xml)

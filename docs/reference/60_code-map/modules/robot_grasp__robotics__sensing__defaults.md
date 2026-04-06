---
type: code-map-module
module: robot_grasp.robotics.sensing.defaults
source_path: src/robot_grasp/robotics/sensing/defaults.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.100000
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.sensing.defaults

- Source file: `src/robot_grasp/robotics/sensing/defaults.py`
- In degree: 12
- Out degree: 0
- Hotspot score: 0.100000
- Instability: 0.000000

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

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 10; imports 0; calls 10; symbols: canonical_tip_material_profile;canonical_tip_body_type)
- [robot_grasp.robotics.sensing.tip_xml_library](robot_grasp__robotics__sensing__tip_xml_library.md) (weight 7; imports 0; calls 7; symbols: default_tip_material_profile_for_family;tip_material_profile_params;canonical_tip_body_type;solref_solimp_from_material;canonical_tip_material_profile)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 7; imports 0; calls 7; symbols: canonical_tip_material_profile;canonical_tip_body_type;default_tip_material_profile_for_family;tip_material_profile_params)
- [robot_grasp.ui.runtime.physics.sensor_config](robot_grasp__ui__runtime__physics__sensor_config.md) (weight 7; imports 1; calls 6; symbols: default_sensor_config_entry;canonical_tip_body_type;default_processor_for_model)
- [robot_grasp.robotics.sensing.factory](robot_grasp__robotics__sensing__factory.md) (weight 5; imports 0; calls 5; symbols: canonical_sensor_model_name;infer_sensor_family)
- [robot_grasp.robotics.sensing.presets](robot_grasp__robotics__sensing__presets.md) (weight 4; imports 0; calls 4; symbols: default_sensor_config_entry;canonical_sensor_model_name;default_tip_material_profile_for_family)
- [robot_grasp.ui.runtime.physics.mixins.sensor](robot_grasp__ui__runtime__physics__mixins__sensor.md) (weight 3; imports 0; calls 3; symbols: infer_sensor_family)
- [robot_grasp.optimization.core.evolution](robot_grasp__optimization__core__evolution.md) (weight 2; imports 0; calls 2; symbols: canonical_tip_body_type;canonical_tip_material_profile)
- [robot_grasp.simulator.pinch_task](robot_grasp__simulator__pinch_task.md) (weight 2; imports 0; calls 2; symbols: infer_sensor_family)
- [robot_grasp.config.xml.tip_injection](robot_grasp__config__xml__tip_injection.md) (weight 1; imports 0; calls 1; symbols: infer_sensor_family)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.shared.state](robot_grasp__ui__runtime__shared__state.md) (weight 1; imports 0; calls 1; symbols: canonical_tip_body_type)

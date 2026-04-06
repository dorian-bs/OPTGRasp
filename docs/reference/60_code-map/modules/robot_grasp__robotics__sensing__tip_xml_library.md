---
type: code-map-module
module: robot_grasp.robotics.sensing.tip_xml_library
source_path: src/robot_grasp/robotics/sensing/tip_xml_library.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.134204
instability: 0.750000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.sensing.tip_xml_library

- Source file: `src/robot_grasp/robotics/sensing/tip_xml_library.py`
- In degree: 1
- Out degree: 3
- Hotspot score: 0.134204
- Instability: 0.750000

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

- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 7; imports 0; calls 7; symbols: default_tip_material_profile_for_family;tip_material_profile_params;canonical_tip_body_type;solref_solimp_from_material;canonical_tip_material_profile)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.config.xml.tip_injection](robot_grasp__config__xml__tip_injection.md) (weight 2; imports 1; calls 1; symbols: render_tip_xml_fragment)

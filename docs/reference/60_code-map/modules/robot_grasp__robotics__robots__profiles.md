---
type: code-map-module
module: robot_grasp.robotics.robots.profiles
source_path: src/robot_grasp/robotics/robots/profiles.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.166891
instability: 0.100000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: medium
---

# robot_grasp.robotics.robots.profiles

- Source file: `src/robot_grasp/robotics/robots/profiles.py`
- In degree: 9
- Out degree: 1
- Hotspot score: 0.166891
- Instability: 0.100000

## Module Intent

- Role: Robot profile and control plugin routing
- Why this module exists: Maps XML morphology to runtime defaults and control plugin behavior.
- Sim-to-real impact: high
- Change risk: medium
- Intent source: namespace (robot_grasp.robotics.robots.*)

### LLM Guardrails

- Keep morphology token matching explicit and test-covered.
- Avoid hidden profile alias behavior.

### Primary Tests

- src/tests/test_robot_profile_defaults.py
- src/tests/test_robot_control_plugins.py

## Imports

- [robot_grasp.config.xml.parser](robot_grasp__config__xml__parser.md) (weight 2; imports 1; calls 1; symbols: parse_xml_root)

## Imported By

- [robot_grasp.config.scenarios.catalog](robot_grasp__config__scenarios__catalog.md) (weight 4; imports 2; calls 2; symbols: default_scenario_for_xml;default_camera_for_xml)
- [robot_grasp.robotics.robots.control_plugins](robot_grasp__robotics__robots__control_plugins.md) (weight 3; imports 1; calls 2; symbols: resolve_robot_profile)
- [robot_grasp.config.scenarios.runtime](robot_grasp__config__scenarios__runtime.md) (weight 2; imports 1; calls 1; symbols: infer_binding_spec)
- [robot_grasp.robotics.sensing.presets](robot_grasp__robotics__sensing__presets.md) (weight 2; imports 1; calls 1; symbols: infer_sensor_layout)
- [robot_grasp.ui.dashboard.interaction.runtime](robot_grasp__ui__dashboard__interaction__runtime.md) (weight 2; imports 1; calls 1; symbols: default_controller_profile_for_xml)
- [robot_grasp.ui.runtime.physics.mixins.bootstrap](robot_grasp__ui__runtime__physics__mixins__bootstrap.md) (weight 2; imports 1; calls 1; symbols: profile_detection_report)
- [robot_grasp.ui.runtime.physics.sensor_config](robot_grasp__ui__runtime__physics__sensor_config.md) (weight 2; imports 1; calls 1; symbols: infer_sensor_layout)
- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 2; imports 1; calls 1; symbols: infer_sensor_layout)

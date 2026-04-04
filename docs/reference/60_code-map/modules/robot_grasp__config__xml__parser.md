---
type: code-map-module
module: robot_grasp.config.xml.parser
source_path: src/robot_grasp/config/xml/parser.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.130252
instability: 0.142857
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.config.xml.parser

- Source file: `src/robot_grasp/config/xml/parser.py`
- In degree: 6
- Out degree: 1
- Hotspot score: 0.130252
- Instability: 0.142857

## Module Intent

- Role: XML ingestion and mutation layer
- Why this module exists: Converts MuJoCo XML assets into runtime-ready model variants without breaking physical assumptions.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: namespace (robot_grasp.config.xml.*)

### LLM Guardrails

- Preserve path-based and string-based XML loading equivalence.
- Avoid silent fallback behavior for malformed XML parameters.

### Primary Tests

- src/tests/test_pinch_task_xml_paths.py
- src/tests/test_robot_control_plugins.py

## Imports

- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.config.scenarios.runtime](robot_grasp__config__scenarios__runtime.md) (weight 6; imports 2; calls 4; symbols: parse_xml_root;read_custom_numerics)
- [robot_grasp.config.xml.controls](robot_grasp__config__xml__controls.md) (weight 2; imports 1; calls 1; symbols: parse_xml_root)
- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 2; imports 1; calls 1; symbols: parse_xml_root)
- [robot_grasp.robotics.control.inference.topology](robot_grasp__robotics__control__inference__topology.md) (weight 2; imports 1; calls 1; symbols: read_custom_numeric)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: parse_xml_root)

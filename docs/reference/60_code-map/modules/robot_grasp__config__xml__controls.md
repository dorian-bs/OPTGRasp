---
type: code-map-module
module: robot_grasp.config.xml.controls
source_path: src/robot_grasp/config/xml/controls.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.120918
instability: 0.500000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.config.xml.controls

- Source file: `src/robot_grasp/config/xml/controls.py`
- In degree: 2
- Out degree: 2
- Hotspot score: 0.120918
- Instability: 0.500000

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

- [robot_grasp.config.xml.parser](robot_grasp__config__xml__parser.md) (weight 2; imports 1; calls 1; symbols: parse_xml_root)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 2; imports 1; calls 1; symbols: infer_runtime_actuator_controls)

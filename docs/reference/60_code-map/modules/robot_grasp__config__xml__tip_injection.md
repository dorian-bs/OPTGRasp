---
type: code-map-module
module: robot_grasp.config.xml.tip_injection
source_path: src/robot_grasp/config/xml/tip_injection.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.183333
instability: 0.750000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.config.xml.tip_injection

- Source file: `src/robot_grasp/config/xml/tip_injection.py`
- In degree: 1
- Out degree: 3
- Hotspot score: 0.183333
- Instability: 0.750000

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

- [robot_grasp.robotics.sensing.tip_xml_library](robot_grasp__robotics__sensing__tip_xml_library.md) (weight 2; imports 1; calls 1; symbols: render_tip_xml_fragment)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 1; imports 0; calls 1; symbols: infer_sensor_family)

## Imported By

- [robot_grasp.config.xml.builder](robot_grasp__config__xml__builder.md) (weight 2; imports 1; calls 1; symbols: inject_modeled_tip_blocks)

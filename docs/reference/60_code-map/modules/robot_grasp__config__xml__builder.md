---
type: code-map-module
module: robot_grasp.config.xml.builder
source_path: src/robot_grasp/config/xml/builder.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.145536
instability: 0.250000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.config.xml.builder

- Source file: `src/robot_grasp/config/xml/builder.py`
- In degree: 3
- Out degree: 1
- Hotspot score: 0.145536
- Instability: 0.250000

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

- [robot_grasp.config.xml.tip_injection](robot_grasp__config__xml__tip_injection.md) (weight 2; imports 1; calls 1; symbols: inject_modeled_tip_blocks)

## Imported By

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 4; imports 2; calls 2; symbols: clear_xml_cache)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 4; imports 2; calls 2; symbols: clear_xml_cache;build_active_xml)

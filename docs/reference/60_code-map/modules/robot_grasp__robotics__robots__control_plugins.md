---
type: code-map-module
module: robot_grasp.robotics.robots.control_plugins
source_path: src/robot_grasp/robotics/robots/control_plugins.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.079748
instability: 0.250000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: medium
---

# robot_grasp.robotics.robots.control_plugins

- Source file: `src/robot_grasp/robotics/robots/control_plugins.py`
- In degree: 3
- Out degree: 1
- Hotspot score: 0.079748
- Instability: 0.250000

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

- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 3; imports 1; calls 2; symbols: resolve_robot_profile)

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.bootstrap](robot_grasp__ui__runtime__physics__mixins__bootstrap.md) (weight 4; imports 2; calls 2; symbols: resolve_robot_control_plugin;plugin_detection_report)
- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 2; imports 1; calls 1; symbols: resolve_robot_control_plugin)

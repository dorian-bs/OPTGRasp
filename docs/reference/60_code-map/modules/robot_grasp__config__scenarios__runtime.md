---
type: code-map-module
module: robot_grasp.config.scenarios.runtime
source_path: src/robot_grasp/config/scenarios/runtime.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.180667
instability: 0.800000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: high
---

# robot_grasp.config.scenarios.runtime

- Source file: `src/robot_grasp/config/scenarios/runtime.py`
- In degree: 1
- Out degree: 4
- Hotspot score: 0.180667
- Instability: 0.800000

## Module Intent

- Role: Scenario behavior contract
- Why this module exists: Defines deterministic task trajectories and scenario synchronization behavior.
- Sim-to-real impact: high
- Change risk: high
- Intent source: namespace (robot_grasp.config.scenarios.*)

### LLM Guardrails

- Keep scenario IDs canonical and deterministic.
- Preserve force-target synchronization semantics.

### Primary Tests

- src/tests/test_optimization_scenario_sampling.py
- src/tests/test_scenario_force_target_sync.py

## Imports

- [robot_grasp.config.xml.parser](robot_grasp__config__xml__parser.md) (weight 6; imports 2; calls 4; symbols: parse_xml_root;read_custom_numerics)
- [robot_grasp.config.scenarios.catalog](robot_grasp__config__scenarios__catalog.md) (weight 5; imports 2; calls 3; symbols: get_scenario;resolve_scenario_id)
- [robot_grasp.config.scenarios.models](robot_grasp__config__scenarios__models.md) (weight 3; imports 2; calls 1; symbols: RobotBinding)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: infer_binding_spec)

## Imported By

- None

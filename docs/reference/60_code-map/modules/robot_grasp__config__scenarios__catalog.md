---
type: code-map-module
module: robot_grasp.config.scenarios.catalog
source_path: src/robot_grasp/config/scenarios/catalog.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.109848
instability: 0.500000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: high
---

# robot_grasp.config.scenarios.catalog

- Source file: `src/robot_grasp/config/scenarios/catalog.py`
- In degree: 2
- Out degree: 2
- Hotspot score: 0.109848
- Instability: 0.500000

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

- [robot_grasp.config.scenarios.models](robot_grasp__config__scenarios__models.md) (weight 6; imports 1; calls 5; symbols: ScenarioDefinition)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 4; imports 2; calls 2; symbols: default_scenario_for_xml;default_camera_for_xml)

## Imported By

- [robot_grasp.config.scenarios.runtime](robot_grasp__config__scenarios__runtime.md) (weight 5; imports 2; calls 3; symbols: get_scenario;resolve_scenario_id)

---
type: code-map-module
module: robot_grasp.config.scenarios.models
source_path: src/robot_grasp/config/scenarios/models.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.027273
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: high
---

# robot_grasp.config.scenarios.models

- Source file: `src/robot_grasp/config/scenarios/models.py`
- In degree: 3
- Out degree: 0
- Hotspot score: 0.027273
- Instability: 0.000000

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

- None

## Imported By

- [robot_grasp.config.scenarios.catalog](robot_grasp__config__scenarios__catalog.md) (weight 6; imports 1; calls 5; symbols: ScenarioDefinition)
- [robot_grasp.config.scenarios.runtime](robot_grasp__config__scenarios__runtime.md) (weight 3; imports 2; calls 1; symbols: RobotBinding)

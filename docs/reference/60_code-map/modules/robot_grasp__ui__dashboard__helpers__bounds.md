---
type: code-map-module
module: robot_grasp.ui.dashboard.helpers.bounds
source_path: src/robot_grasp/ui/dashboard/helpers/bounds.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.016667
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.helpers.bounds

- Source file: `src/robot_grasp/ui/dashboard/helpers/bounds.py`
- In degree: 2
- Out degree: 0
- Hotspot score: 0.016667
- Instability: 0.000000

## Module Intent

- Role: Interactive tuning and visualization surface
- Why this module exists: Provides human-in-the-loop controls, persistence actions, and telemetry visualization.
- Sim-to-real impact: supporting
- Change risk: medium
- Intent source: namespace (robot_grasp.ui.dashboard.*)

### LLM Guardrails

- Do not call DearPyGui item APIs from worker threads.
- Preserve UI-to-shared-state write semantics and naming contracts.

### Primary Tests

- src/tests/test_dashboard_helpers.py
- src/tests/test_dashboard_mixin_characterization.py

## Imports

- None

## Imported By

- [robot_grasp.ui.dashboard.helpers.persistence_payloads](robot_grasp__ui__dashboard__helpers__persistence_payloads.md) (weight 2; imports 1; calls 1; symbols: sanitize_scenario_runtime_tuning)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 2; imports 1; calls 1; symbols: infer_position_target_bounds)

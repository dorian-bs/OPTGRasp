---
type: code-map-module
module: robot_grasp.ui.dashboard.manager
source_path: src/robot_grasp/ui/dashboard/manager.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.519044
instability: 0.900000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.manager

- Source file: `src/robot_grasp/ui/dashboard/manager.py`
- In degree: 1
- Out degree: 9
- Hotspot score: 0.519044
- Instability: 0.900000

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 2; imports 1; calls 1; symbols: optimization_preferences_defaults)
- [robot_grasp.ui.dashboard.mixins.camera](robot_grasp__ui__dashboard__mixins__camera.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.mixins.controls](robot_grasp__ui__dashboard__mixins__controls.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.mixins.layout](robot_grasp__ui__dashboard__mixins__layout.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.mixins.optimization](robot_grasp__ui__dashboard__mixins__optimization.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.mixins.persistence](robot_grasp__ui__dashboard__mixins__persistence.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.mixins.plotting](robot_grasp__ui__dashboard__mixins__plotting.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.mixins.runtime](robot_grasp__ui__dashboard__mixins__runtime.md) (weight 1; imports 1; calls 0)

## Imported By

- None

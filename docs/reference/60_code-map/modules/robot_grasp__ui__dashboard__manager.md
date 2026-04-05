---
type: code-map-module
module: robot_grasp.ui.dashboard.manager
source_path: src/robot_grasp/ui/dashboard/manager.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.500333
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
- Hotspot score: 0.500333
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
- [robot_grasp.ui.dashboard.interaction.camera](robot_grasp__ui__dashboard__interaction__camera.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.interaction.layout](robot_grasp__ui__dashboard__interaction__layout.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.analysis.persistence](robot_grasp__ui__dashboard__analysis__persistence.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.analysis.plotting](robot_grasp__ui__dashboard__analysis__plotting.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.interaction.runtime](robot_grasp__ui__dashboard__interaction__runtime.md) (weight 1; imports 1; calls 0)

## Imported By

- None

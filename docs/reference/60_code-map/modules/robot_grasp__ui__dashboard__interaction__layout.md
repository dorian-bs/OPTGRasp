---
type: code-map-module
module: robot_grasp.ui.dashboard.interaction.layout
source_path: src/robot_grasp/ui/dashboard/interaction/layout.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.182572
instability: 0.666667
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.interaction.layout

- Source file: `src/robot_grasp/ui/dashboard/interaction/layout.py`
- In degree: 2
- Out degree: 4
- Hotspot score: 0.182572
- Instability: 0.666667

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 9; imports 1; calls 8; symbols: get;mpc_q_to_log10;mpc_r_to_log10;canonical_optimization_fidelity_profile)
- [robot_grasp.ui.dashboard.helpers.layout_geometry](robot_grasp__ui__dashboard__helpers__layout_geometry.md) (weight 2; imports 1; calls 1; symbols: compute_responsive_layout_metrics)

## Imported By

- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

---
type: code-map-module
module: robot_grasp.ui.dashboard.analysis.plotting
source_path: src/robot_grasp/ui/dashboard/analysis/plotting.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.154917
instability: 0.600000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.analysis.plotting

- Source file: `src/robot_grasp/ui/dashboard/analysis/plotting.py`
- In degree: 2
- Out degree: 3
- Hotspot score: 0.154917
- Instability: 0.600000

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;get)
- [robot_grasp.ui.dashboard.helpers.mapping](robot_grasp__ui__dashboard__helpers__mapping.md) (weight 4; imports 2; calls 2; symbols: numeric_label;categorical_label)
- [robot_grasp.ui.dashboard.helpers.normalization](robot_grasp__ui__dashboard__helpers__normalization.md) (weight 2; imports 1; calls 1; symbols: normalize_plot_slot_assignments)

## Imported By

- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

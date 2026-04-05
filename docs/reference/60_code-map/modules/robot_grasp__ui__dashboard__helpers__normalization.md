---
type: code-map-module
module: robot_grasp.ui.dashboard.helpers.normalization
source_path: src/robot_grasp/ui/dashboard/helpers/normalization.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.041667
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.helpers.normalization

- Source file: `src/robot_grasp/ui/dashboard/helpers/normalization.py`
- In degree: 5
- Out degree: 0
- Hotspot score: 0.041667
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

- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 13; imports 3; calls 10; symbols: clamp_int;normalize_range_pair;clamp_float)
- [robot_grasp.ui.dashboard.analysis.persistence](robot_grasp__ui__dashboard__analysis__persistence.md) (weight 5; imports 1; calls 4; symbols: clamp_float)
- [robot_grasp.ui.dashboard.helpers.persistence_payloads](robot_grasp__ui__dashboard__helpers__persistence_payloads.md) (weight 4; imports 2; calls 2; symbols: normalize_plot_slot_assignments;clamp_float)
- [robot_grasp.ui.dashboard.analysis.plotting](robot_grasp__ui__dashboard__analysis__plotting.md) (weight 2; imports 1; calls 1; symbols: normalize_plot_slot_assignments)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 2; imports 1; calls 1; symbols: clamp_float)

---
type: code-map-module
module: robot_grasp.ui.dashboard.helpers.persistence_payloads
source_path: src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.118167
instability: 0.666667
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.helpers.persistence_payloads

- Source file: `src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py`
- In degree: 1
- Out degree: 2
- Hotspot score: 0.118167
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

- [robot_grasp.ui.dashboard.helpers.normalization](robot_grasp__ui__dashboard__helpers__normalization.md) (weight 4; imports 2; calls 2; symbols: normalize_plot_slot_assignments;clamp_float)
- [robot_grasp.ui.dashboard.helpers.bounds](robot_grasp__ui__dashboard__helpers__bounds.md) (weight 2; imports 1; calls 1; symbols: sanitize_scenario_runtime_tuning)

## Imported By

- [robot_grasp.ui.dashboard.analysis.persistence](robot_grasp__ui__dashboard__analysis__persistence.md) (weight 14; imports 7; calls 7; symbols: build_full_setup_recipe_payload;parse_setup_recipe_pieces;normalize_noise_components_from_xml_piece;normalize_scenario_tuning_from_piece;normalize_sensor_overrides_for_recipe;build_compact_setup_recipe_payload;normalize_plot_slot_assignments_from_piece)

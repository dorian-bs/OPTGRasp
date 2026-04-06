---
type: code-map-module
module: robot_grasp.ui.dashboard.analysis.persistence
source_path: src/robot_grasp/ui/dashboard/analysis/persistence.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.163480
instability: 0.666667
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.analysis.persistence

- Source file: `src/robot_grasp/ui/dashboard/analysis/persistence.py`
- In degree: 2
- Out degree: 4
- Hotspot score: 0.163480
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

- [robot_grasp.ui.dashboard.helpers.persistence_payloads](robot_grasp__ui__dashboard__helpers__persistence_payloads.md) (weight 14; imports 7; calls 7; symbols: build_full_setup_recipe_payload;parse_setup_recipe_pieces;normalize_noise_components_from_xml_piece;normalize_scenario_tuning_from_piece;normalize_sensor_overrides_for_recipe;build_compact_setup_recipe_payload;normalize_plot_slot_assignments_from_piece)
- [robot_grasp.ui.dashboard.helpers.normalization](robot_grasp__ui__dashboard__helpers__normalization.md) (weight 5; imports 1; calls 4; symbols: clamp_float)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;get)

## Imported By

- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

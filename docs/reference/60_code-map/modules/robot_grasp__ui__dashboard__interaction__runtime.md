---
type: code-map-module
module: robot_grasp.ui.dashboard.interaction.runtime
source_path: src/robot_grasp/ui/dashboard/interaction/runtime.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.218512
instability: 0.714286
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.dashboard.interaction.runtime

- Source file: `src/robot_grasp/ui/dashboard/interaction/runtime.py`
- In degree: 2
- Out degree: 5
- Hotspot score: 0.218512
- Instability: 0.714286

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

- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: default_controller_profile_for_xml)
- [robot_grasp.ui.runtime.shared.camera](robot_grasp__ui__runtime__shared__camera.md) (weight 2; imports 1; calls 1; symbols: apply_camera_config_to_state)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.dashboard.manager](robot_grasp__ui__dashboard__manager.md) (weight 1; imports 1; calls 0)

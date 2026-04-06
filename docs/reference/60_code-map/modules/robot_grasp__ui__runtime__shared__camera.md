---
type: code-map-module
module: robot_grasp.ui.runtime.shared.camera
source_path: src/robot_grasp/ui/runtime/shared/camera.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.025000
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: high
---

# robot_grasp.ui.runtime.shared.camera

- Source file: `src/robot_grasp/ui/runtime/shared/camera.py`
- In degree: 3
- Out degree: 0
- Hotspot score: 0.025000
- Instability: 0.000000

## Module Intent

- Role: Cross-thread state contract
- Why this module exists: Defines lock-protected shared state and persistence used by UI and physics threads.
- Sim-to-real impact: high
- Change risk: high
- Intent source: namespace (robot_grasp.ui.runtime.shared.*)

### LLM Guardrails

- Preserve lock-safe read/write boundaries.
- Keep persistence schema changes explicit and versioned.

### Primary Tests

- src/tests/test_shared_state_controller_io.py
- src/tests/test_runtime_sample_queue.py

## Imports

- None

## Imported By

- [robot_grasp.ui.dashboard.interaction.runtime](robot_grasp__ui__dashboard__interaction__runtime.md) (weight 2; imports 1; calls 1; symbols: apply_camera_config_to_state)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 2; imports 1; calls 1; symbols: apply_camera_config_to_state)

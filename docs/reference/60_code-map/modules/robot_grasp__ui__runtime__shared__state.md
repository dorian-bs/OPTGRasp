---
type: code-map-module
module: robot_grasp.ui.runtime.shared.state
source_path: src/robot_grasp/ui/runtime/shared/state.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.189667
instability: 0.800000
in_cycle: 0
intent_source: module
sim_to_real_impact: high
change_risk: high
---

# robot_grasp.ui.runtime.shared.state

- Source file: `src/robot_grasp/ui/runtime/shared/state.py`
- In degree: 1
- Out degree: 4
- Hotspot score: 0.189667
- Instability: 0.800000

## Module Intent

- Role: Canonical shared-state and persistence owner
- Why this module exists: Holds cross-thread runtime state and persistence schema used by UI and physics runtime.
- Sim-to-real impact: high
- Change risk: high
- Intent source: module (robot_grasp.ui.runtime.shared.state)

### LLM Guardrails

- Preserve lock discipline for fields accessed by both UI and physics threads.
- Use explicit schema versioning for persistence payload shape changes.

### Primary Tests

- src/tests/test_shared_state_controller_io.py
- src/tests/test_runtime_sample_queue.py

## Imports

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 33; imports 1; calls 32; symbols: get;canonical_input_filter_method;canonical_object_material_preset;optimization_preferences_defaults;canonical_optimization_fidelity_profile;canonical_force_command_mode)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 1; imports 0; calls 1; symbols: canonical_tip_body_type)

## Imported By

- None

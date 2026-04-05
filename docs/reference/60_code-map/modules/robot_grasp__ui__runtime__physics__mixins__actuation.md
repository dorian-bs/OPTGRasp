---
type: code-map-module
module: robot_grasp.ui.runtime.physics.mixins.actuation
source_path: src/robot_grasp/ui/runtime/physics/mixins/actuation.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.116833
instability: 0.500000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.mixins.actuation

- Source file: `src/robot_grasp/ui/runtime/physics/mixins/actuation.py`
- In degree: 2
- Out degree: 2
- Hotspot score: 0.116833
- Instability: 0.500000

## Module Intent

- Role: Real-time physics orchestration
- Why this module exists: Coordinates observation, control, stepping, render pacing, and telemetry publishing.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: namespace (robot_grasp.ui.runtime.physics.*)

### LLM Guardrails

- Do not violate controller cadence or control-step quantization invariants.
- Preserve deterministic reset and warmup behavior.

### Primary Tests

- src/tests/test_physics_thread_gripper_mapping.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py

## Imports

- [robot_grasp.robotics.control.inference.topology](robot_grasp__robotics__control__inference__topology.md) (weight 3; imports 3; calls 0)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 1; imports 1; calls 0)

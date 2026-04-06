---
type: code-map-module
module: robot_grasp.ui.runtime.physics.mixins.loop
source_path: src/robot_grasp/ui/runtime/physics/mixins/loop.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.097917
instability: 0.500000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.mixins.loop

- Source file: `src/robot_grasp/ui/runtime/physics/mixins/loop.py`
- In degree: 2
- Out degree: 2
- Hotspot score: 0.097917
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

- [robot_grasp.robotics.sensing.utils](robot_grasp__robotics__sensing__utils.md) (weight 5; imports 2; calls 3; symbols: obs_scalar;torque_scalar)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 3; imports 1; calls 2; symbols: clamp_scenario_target_force;canonical_force_command_mode)

## Imported By

- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 1; imports 1; calls 0)

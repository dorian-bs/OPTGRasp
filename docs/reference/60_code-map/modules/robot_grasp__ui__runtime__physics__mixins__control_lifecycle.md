---
type: code-map-module
module: robot_grasp.ui.runtime.physics.mixins.control_lifecycle
source_path: src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.166167
instability: 0.600000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.mixins.control_lifecycle

- Source file: `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py`
- In degree: 2
- Out degree: 3
- Hotspot score: 0.166167
- Instability: 0.600000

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 4; imports 1; calls 3; symbols: canonical_input_filter_method;canonical_force_command_mode)
- [robot_grasp.robotics.control.mpc](robot_grasp__robotics__control__mpc.md) (weight 2; imports 1; calls 1; symbols: RobustGraspMPC)
- [robot_grasp.robotics.control.pid](robot_grasp__robotics__control__pid.md) (weight 2; imports 1; calls 1; symbols: PIDController)

## Imported By

- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 1; imports 1; calls 0)

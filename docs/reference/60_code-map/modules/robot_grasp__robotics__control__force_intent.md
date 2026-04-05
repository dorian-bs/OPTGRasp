---
type: code-map-module
module: robot_grasp.robotics.control.force_intent
source_path: src/robot_grasp/robotics/control/force_intent.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.120833
instability: 0.250000
in_cycle: 1
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.control.force_intent

- Source file: `src/robot_grasp/robotics/control/force_intent.py`
- In degree: 3
- Out degree: 1
- Hotspot score: 0.120833
- Instability: 0.250000

## Module Intent

- Role: Closed-loop force control
- Why this module exists: Implements bounded force control logic (PID and MPC) used for physically meaningful grasp behavior.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: namespace (robot_grasp.robotics.control.*)

### LLM Guardrails

- Keep output bounds and fallback semantics deterministic.
- Treat oscillation or overshoot regressions as blocking defects.

### Primary Tests

- src/tests/test_mpc_controller.py
- src/tests/test_pid_controller.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py

## Imports

- None

## Imported By

- [robot_grasp.robotics.control.mpc](robot_grasp__robotics__control__mpc.md) (weight 7; imports 4; calls 3; symbols: ReleaseContactState;ForceIntentPolicy;ForceIntentPolicyConfig)
- [robot_grasp.robotics.control.pid](robot_grasp__robotics__control__pid.md) (weight 7; imports 4; calls 3; symbols: ReleaseContactState;ForceIntentPolicy;ForceIntentPolicyConfig)

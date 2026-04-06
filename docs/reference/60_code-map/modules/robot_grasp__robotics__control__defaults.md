---
type: code-map-module
module: robot_grasp.robotics.control.defaults
source_path: src/robot_grasp/robotics/control/defaults.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.008333
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.control.defaults

- Source file: `src/robot_grasp/robotics/control/defaults.py`
- In degree: 1
- Out degree: 0
- Hotspot score: 0.008333
- Instability: 0.000000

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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 1; imports 1; calls 0)

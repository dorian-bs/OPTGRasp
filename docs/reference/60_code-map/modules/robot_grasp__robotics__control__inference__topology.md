---
type: code-map-module
module: robot_grasp.robotics.control.inference.topology
source_path: src/robot_grasp/robotics/control/inference/topology.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.080855
instability: 0.250000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.control.inference.topology

- Source file: `src/robot_grasp/robotics/control/inference/topology.py`
- In degree: 3
- Out degree: 1
- Hotspot score: 0.080855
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

- [robot_grasp.config.xml.parser](robot_grasp__config__xml__parser.md) (weight 2; imports 1; calls 1; symbols: read_custom_numeric)

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.actuation](robot_grasp__ui__runtime__physics__mixins__actuation.md) (weight 3; imports 3; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 2; imports 1; calls 1; symbols: infer_gripper_topology)

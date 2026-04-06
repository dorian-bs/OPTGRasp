---
type: code-map-module
module: robot_grasp.robotics.control.mpc
source_path: src/robot_grasp/robotics/control/mpc.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.224485
instability: 0.600000
in_cycle: 1
intent_source: module
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.control.mpc

- Source file: `src/robot_grasp/robotics/control/mpc.py`
- In degree: 2
- Out degree: 3
- Hotspot score: 0.224485
- Instability: 0.600000

## Module Intent

- Role: Robust MPC controller
- Why this module exists: Provides mode-aware constrained force control for complex contact regimes.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: module (robot_grasp.robotics.control.mpc)

### LLM Guardrails

- Preserve bounded fallback behavior for solver failures.
- Keep mode detection and horizon refresh behavior reproducible.

### Primary Tests

- src/tests/test_mpc_controller.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py

## Imports

- [robot_grasp.robotics.control.force_intent](robot_grasp__robotics__control__force_intent.md) (weight 7; imports 4; calls 3; symbols: ReleaseContactState;ForceIntentPolicy;ForceIntentPolicyConfig)
- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 2; imports 1; calls 1; symbols: log_event)

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) (weight 2; imports 1; calls 1; symbols: RobustGraspMPC)

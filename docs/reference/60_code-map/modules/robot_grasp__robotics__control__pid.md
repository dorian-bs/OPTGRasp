---
type: code-map-module
module: robot_grasp.robotics.control.pid
source_path: src/robot_grasp/robotics/control/pid.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.172583
instability: 0.500000
in_cycle: 1
intent_source: module
sim_to_real_impact: high
change_risk: medium
---

# robot_grasp.robotics.control.pid

- Source file: `src/robot_grasp/robotics/control/pid.py`
- In degree: 2
- Out degree: 2
- Hotspot score: 0.172583
- Instability: 0.500000

## Module Intent

- Role: PID baseline controller
- Why this module exists: Provides robust low-complexity force control baseline and fallback path.
- Sim-to-real impact: high
- Change risk: medium
- Intent source: module (robot_grasp.robotics.control.pid)

### LLM Guardrails

- Keep anti-windup and bounded output behavior stable.
- Treat low-force oscillation regressions as blocking issues.

### Primary Tests

- src/tests/test_pid_controller.py

## Imports

- [robot_grasp.robotics.control.force_intent](robot_grasp__robotics__control__force_intent.md) (weight 7; imports 4; calls 3; symbols: ReleaseContactState;ForceIntentPolicy;ForceIntentPolicyConfig)

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) (weight 2; imports 1; calls 1; symbols: PIDController)

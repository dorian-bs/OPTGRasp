---
type: code-map-module
module: robot_grasp.simulator.pinch_task
source_path: src/robot_grasp/simulator/pinch_task.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.230167
instability: 0.666667
in_cycle: 0
intent_source: module
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.simulator.pinch_task

- Source file: `src/robot_grasp/simulator/pinch_task.py`
- In degree: 2
- Out degree: 4
- Hotspot score: 0.230167
- Instability: 0.666667

## Module Intent

- Role: MuJoCo pinch-task adapter
- Why this module exists: Wraps MuJoCo model/data stepping with sensor processor integration and runtime-safe reset behavior.
- Sim-to-real impact: critical
- Change risk: high
- Intent source: module (robot_grasp.simulator.pinch_task)

### LLM Guardrails

- Preserve consistency between XML path and XML string loading modes.
- Keep sensor processor invocation order stable across resets and steps.

### Primary Tests

- src/tests/test_pinch_task_xml_paths.py

## Imports

- [robot_grasp.robotics.sensing.factory](robot_grasp__robotics__sensing__factory.md) (weight 2; imports 1; calls 1; symbols: build_sensor_processor)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)
- [robot_grasp.robotics.sensing.defaults](robot_grasp__robotics__sensing__defaults.md) (weight 1; imports 0; calls 1; symbols: infer_sensor_family)

## Imported By

- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 3; imports 1; calls 2; symbols: PinchTaskEnv)

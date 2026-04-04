---
type: code-map-module
module: robot_grasp.ui.runtime.app
source_path: src/robot_grasp/ui/runtime/app.py
generated_at: 2026-04-04T15:37:16.911215+00:00
hotspot_score: 0.294185
instability: 0.800000
in_cycle: 0
intent_source: default
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.ui.runtime.app

- Source file: `src/robot_grasp/ui/runtime/app.py`
- In degree: 1
- Out degree: 4
- Hotspot score: 0.294185
- Instability: 0.800000

## Module Intent

- Role: General supporting module
- Why this module exists: Supports OPT simulator workflows; preserve deterministic behavior and avoid changes that reduce sim-to-real realism.
- Sim-to-real impact: supporting
- Change risk: medium
- Intent source: default

### LLM Guardrails

- Keep behavior deterministic under fixed seed and fixed scenario input.
- Prefer explicit contracts and fail-fast validation over hidden coercion.
- Avoid compatibility branches unless they are safety-critical.

### Primary Tests

- None

## Imports

- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)

## Imported By

- [run.testing_ui.run_ui](run__testing_ui__run_ui.md) (weight 2; imports 1; calls 1; symbols: run_interactive_ui)

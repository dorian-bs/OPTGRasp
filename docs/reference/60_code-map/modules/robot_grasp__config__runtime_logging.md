---
type: code-map-module
module: robot_grasp.config.runtime_logging
source_path: src/robot_grasp/config/runtime_logging.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.098445
instability: 0.125000
in_cycle: 0
intent_source: default
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.config.runtime_logging

- Source file: `src/robot_grasp/config/runtime_logging.py`
- In degree: 7
- Out degree: 1
- Hotspot score: 0.098445
- Instability: 0.125000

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

- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- [run.optimization.run_headless_optimization](run__optimization__run_headless_optimization.md) (weight 6; imports 2; calls 4; symbols: log_event;configure_runtime_logging)
- [run.model_validation.train_a2_surrogate](run__model_validation__train_a2_surrogate.md) (weight 5; imports 2; calls 3; symbols: log_event;configure_runtime_logging)
- [run.testing_ui.run_ui](run__testing_ui__run_ui.md) (weight 4; imports 2; calls 2; symbols: configure_runtime_logging;log_event)
- [robot_grasp.ui.runtime.physics.mixins.bootstrap](robot_grasp__ui__runtime__physics__mixins__bootstrap.md) (weight 4; imports 1; calls 3; symbols: log_event)
- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 3; imports 1; calls 2; symbols: log_event)
- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 2; imports 1; calls 1; symbols: log_event)
- [robot_grasp.robotics.control.mpc](robot_grasp__robotics__control__mpc.md) (weight 2; imports 1; calls 1; symbols: log_event)

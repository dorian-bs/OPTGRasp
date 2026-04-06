---
type: code-map-module
module: robot_grasp.ui.runtime.physics.mixins.bootstrap
source_path: src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.191192
instability: 0.714286
in_cycle: 0
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.ui.runtime.physics.mixins.bootstrap

- Source file: `src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py`
- In degree: 2
- Out degree: 5
- Hotspot score: 0.191192
- Instability: 0.714286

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

- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 4; imports 1; calls 3; symbols: log_event)
- [robot_grasp.robotics.robots.control_plugins](robot_grasp__robotics__robots__control_plugins.md) (weight 4; imports 2; calls 2; symbols: resolve_robot_control_plugin;plugin_detection_report)
- [robot_grasp.robotics.robots.profiles](robot_grasp__robotics__robots__profiles.md) (weight 2; imports 1; calls 1; symbols: profile_detection_report)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 1; imports 1; calls 0)

## Imported By

- [robot_grasp.ui.runtime.physics.thread](robot_grasp__ui__runtime__physics__thread.md) (weight 1; imports 1; calls 0)

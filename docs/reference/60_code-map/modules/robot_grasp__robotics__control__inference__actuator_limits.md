---
type: code-map-module
module: robot_grasp.robotics.control.inference.actuator_limits
source_path: src/robot_grasp/robotics/control/inference/actuator_limits.py
generated_at: 2026-04-05T00:08:43.818440+00:00
hotspot_score: 0.343833
instability: 0.200000
in_cycle: 1
intent_source: namespace
sim_to_real_impact: critical
change_risk: high
---

# robot_grasp.robotics.control.inference.actuator_limits

- Source file: `src/robot_grasp/robotics/control/inference/actuator_limits.py`
- In degree: 8
- Out degree: 2
- Hotspot score: 0.343833
- Instability: 0.200000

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

- [robot_grasp.config.xml.parser](robot_grasp__config__xml__parser.md) (weight 2; imports 1; calls 1; symbols: parse_xml_root)

## Imported By

- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 4; imports 2; calls 2; symbols: infer_pid_gain_bounds;infer_lift_target_bounds)
- [run.architecture.profile_mpc_rate_horizon_speed](run__architecture__profile_mpc_rate_horizon_speed.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [run.architecture.profile_runtime_pipeline](run__architecture__profile_runtime_pipeline.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [run.architecture.profile_runtime_ui_coupling](run__architecture__profile_runtime_ui_coupling.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [robot_grasp.ui.runtime.app](robot_grasp__ui__runtime__app.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)

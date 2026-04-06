---
type: code-map-module
module: robot_grasp.optimization.headless_runner
source_path: src/robot_grasp/optimization/headless_runner.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.544854
instability: 0.692308
in_cycle: 0
intent_source: module
sim_to_real_impact: supporting
change_risk: medium
---

# robot_grasp.optimization.headless_runner

- Source file: `src/robot_grasp/optimization/headless_runner.py`
- In degree: 4
- Out degree: 9
- Hotspot score: 0.544854
- Instability: 0.692308

## Module Intent

- Role: Headless optimization orchestration
- Why this module exists: Reuses optimization logic without UI renderer for reproducible and scalable search runs.
- Sim-to-real impact: supporting
- Change risk: medium
- Intent source: module (robot_grasp.optimization.headless_runner)

### LLM Guardrails

- Preserve reset-cycle synchronization between batch XML runs.
- Keep progress payload schema stable for automation tools.

### Primary Tests

- src/tests/test_optimization_runtime_speed_scale.py

## Imports

- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 2; imports 1; calls 1; symbols: log_event)
- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 2; imports 1; calls 1; symbols: optimization_preferences_defaults)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 1; imports 1; calls 0)

## Imported By

- [run.architecture.profile_parallel_optimization](run__architecture__profile_parallel_optimization.md) (weight 4; imports 2; calls 2; symbols: run_headless_optimization_batch;discover_optimizable_xmls)
- [run.optimization.run_headless_optimization](run__optimization__run_headless_optimization.md) (weight 4; imports 2; calls 2; symbols: run_headless_optimization_batch;discover_optimizable_xmls)
- [run.architecture.profile_max_timescale](run__architecture__profile_max_timescale.md) (weight 3; imports 2; calls 1; symbols: run_headless_optimization_batch)

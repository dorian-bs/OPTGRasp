---
type: code-map-module
module: robot_grasp.config.paths
source_path: src/robot_grasp/config/paths.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.150000
instability: 0.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: high
---

# robot_grasp.config.paths

- Source file: `src/robot_grasp/config/paths.py`
- In degree: 18
- Out degree: 0
- Hotspot score: 0.150000
- Instability: 0.000000

## Module Intent

- Role: Repository path contract
- Why this module exists: Defines canonical filesystem locations used by runtime, optimization, and validation flows.
- Sim-to-real impact: supporting
- Change risk: high
- Intent source: namespace (robot_grasp.config.paths)

### LLM Guardrails

- Do not relocate core directories without updating all entrypoints and scripts.
- Keep path constants absolute and deterministic across OS variants.

### Primary Tests

- src/tests/test_defaults_modules.py

## Imports

- None

## Imported By

- [run.model_validation.train_a2_surrogate](run__model_validation__train_a2_surrogate.md) (weight 3; imports 3; calls 0)
- [run.architecture.profile_mpc_rate_horizon_speed](run__architecture__profile_mpc_rate_horizon_speed.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [run.architecture.profile_runtime_pipeline](run__architecture__profile_runtime_pipeline.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [run.architecture.profile_runtime_ui_coupling](run__architecture__profile_runtime_ui_coupling.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [robot_grasp.ui.dashboard.interaction.controls](robot_grasp__ui__dashboard__interaction__controls.md) (weight 2; imports 2; calls 0)
- [robot_grasp.ui.dashboard.interaction.runtime](robot_grasp__ui__dashboard__interaction__runtime.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [run.architecture.profile_parallel_optimization](run__architecture__profile_parallel_optimization.md) (weight 1; imports 1; calls 0)
- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 1; imports 1; calls 0)
- [robot_grasp.config.xml.controls](robot_grasp__config__xml__controls.md) (weight 1; imports 1; calls 0)
- [robot_grasp.config.xml.parser](robot_grasp__config__xml__parser.md) (weight 1; imports 1; calls 0)
- [robot_grasp.robotics.sensing.tip_xml_library](robot_grasp__robotics__sensing__tip_xml_library.md) (weight 1; imports 1; calls 0)
- [robot_grasp.simulator.pinch_task](robot_grasp__simulator__pinch_task.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.dashboard.analysis.optimization](robot_grasp__ui__dashboard__analysis__optimization.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.bootstrap](robot_grasp__ui__runtime__physics__mixins__bootstrap.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.physics.mixins.env](robot_grasp__ui__runtime__physics__mixins__env.md) (weight 1; imports 1; calls 0)
- [robot_grasp.ui.runtime.shared.state](robot_grasp__ui__runtime__shared__state.md) (weight 1; imports 1; calls 0)

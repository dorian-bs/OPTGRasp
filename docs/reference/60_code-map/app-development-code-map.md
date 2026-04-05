---
type: code-map-index
status: generated
updated: 2026-04-05
tags: [architecture, code-map, obsidian, generated]
---

# App Development Code Map

Auto-generated module relationship notes for Obsidian graph exploration.

## Snapshot

- Generated at: 2026-04-05T09:43:49.043823+00:00
- Modules: 61
- Directed edges: 139
- Modules in cycles: 4
- Intent registry loaded: yes
- Modules with module-level intent: 8
- Modules with namespace-level intent: 51
- Modules using default intent: 2

## Top Hotspots

| Rank | Module | Hotspot | In | Out | Cycle |
|---:|---|---:|---:|---:|---:|
| 1 | [robot_grasp.ui.runtime.physics.thread](modules/robot_grasp__ui__runtime__physics__thread.md) | 0.757576 | 1 | 10 | 0 |
| 2 | [robot_grasp.ui.dashboard.analysis.optimization](modules/robot_grasp__ui__dashboard__analysis__optimization.md) | 0.570250 | 3 | 12 | 0 |
| 3 | [robot_grasp.ui.runtime.physics.mixins.env](modules/robot_grasp__ui__runtime__physics__mixins__env.md) | 0.512985 | 2 | 9 | 0 |
| 4 | [robot_grasp.ui.dashboard.manager](modules/robot_grasp__ui__dashboard__manager.md) | 0.500333 | 1 | 9 | 0 |
| 5 | [robot_grasp.ui.dashboard.interaction.controls](modules/robot_grasp__ui__dashboard__interaction__controls.md) | 0.500083 | 4 | 12 | 0 |
| 6 | [robot_grasp.optimization.headless_runner](modules/robot_grasp__optimization__headless_runner.md) | 0.487750 | 3 | 9 | 0 |
| 7 | [robot_grasp.robotics.control.inference.actuator_limits](modules/robot_grasp__robotics__control__inference__actuator_limits.md) | 0.343833 | 8 | 2 | 1 |
| 8 | [robot_grasp.ui.runtime.shared.defaults](modules/robot_grasp__ui__runtime__shared__defaults.md) | 0.338859 | 24 | 2 | 0 |
| 9 | [robot_grasp.ui.runtime.app](modules/robot_grasp__ui__runtime__app.md) | 0.278333 | 1 | 5 | 0 |
| 10 | [robot_grasp.simulator.pinch_task](modules/robot_grasp__simulator__pinch_task.md) | 0.230167 | 2 | 4 | 0 |
| 11 | [robot_grasp.ui.runtime.physics.mixins.bootstrap](modules/robot_grasp__ui__runtime__physics__mixins__bootstrap.md) | 0.225262 | 2 | 5 | 0 |
| 12 | [robot_grasp.ui.dashboard.interaction.runtime](modules/robot_grasp__ui__dashboard__interaction__runtime.md) | 0.218512 | 2 | 5 | 0 |
| 13 | [run.architecture.profile_mpc_rate_horizon_speed](modules/run__architecture__profile_mpc_rate_horizon_speed.md) | 0.204167 | 0 | 5 | 0 |
| 14 | [run.architecture.profile_runtime_pipeline](modules/run__architecture__profile_runtime_pipeline.md) | 0.204167 | 0 | 5 | 0 |
| 15 | [run.architecture.profile_runtime_ui_coupling](modules/run__architecture__profile_runtime_ui_coupling.md) | 0.204167 | 0 | 5 | 0 |
| 16 | [robot_grasp.ui.runtime.shared.state](modules/robot_grasp__ui__runtime__shared__state.md) | 0.189667 | 1 | 4 | 0 |
| 17 | [robot_grasp.ui.runtime.physics.mixins.sensor](modules/robot_grasp__ui__runtime__physics__mixins__sensor.md) | 0.186167 | 2 | 4 | 0 |
| 18 | [robot_grasp.ui.runtime.physics.sensor_config](modules/robot_grasp__ui__runtime__physics__sensor_config.md) | 0.185667 | 1 | 4 | 0 |
| 19 | [robot_grasp.config.xml.tip_injection](modules/robot_grasp__config__xml__tip_injection.md) | 0.183333 | 1 | 3 | 0 |
| 20 | [robot_grasp.config.scenarios.runtime](modules/robot_grasp__config__scenarios__runtime.md) | 0.180667 | 1 | 4 | 0 |
| 21 | [robot_grasp.ui.dashboard.analysis.persistence](modules/robot_grasp__ui__dashboard__analysis__persistence.md) | 0.177917 | 2 | 4 | 0 |
| 22 | [robot_grasp.ui.dashboard.interaction.layout](modules/robot_grasp__ui__dashboard__interaction__layout.md) | 0.176417 | 2 | 4 | 0 |
| 23 | [robot_grasp.optimization.core.evolution](modules/robot_grasp__optimization__core__evolution.md) | 0.175976 | 3 | 4 | 0 |
| 24 | [robot_grasp.robotics.sensing.factory](modules/robot_grasp__robotics__sensing__factory.md) | 0.175833 | 1 | 3 | 0 |
| 25 | [robot_grasp.robotics.control.mpc](modules/robot_grasp__robotics__control__mpc.md) | 0.172583 | 2 | 2 | 1 |
| 26 | [robot_grasp.robotics.control.pid](modules/robot_grasp__robotics__control__pid.md) | 0.172583 | 2 | 2 | 1 |
| 27 | [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](modules/robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) | 0.166167 | 2 | 3 | 0 |
| 28 | [run.architecture.profile_parallel_optimization](modules/run__architecture__profile_parallel_optimization.md) | 0.162500 | 0 | 3 | 0 |
| 29 | [run.model_validation.train_a2_surrogate](modules/run__model_validation__train_a2_surrogate.md) | 0.162500 | 0 | 3 | 0 |
| 30 | [robot_grasp.ui.dashboard.analysis.plotting](modules/robot_grasp__ui__dashboard__analysis__plotting.md) | 0.154917 | 2 | 3 | 0 |

## Notes

- Per-module notes are generated under `60_code-map/modules/`.
- Intent registry: `module-intent-registry.json`.
- Regenerate with: `bash src/scripts/generate_obsidian_map.sh`.
- Re-run after meaningful architecture changes or large refactors.

---
type: code-map-index
status: generated
updated: 2026-04-04
tags: [architecture, code-map, obsidian, generated]
---

# App Development Code Map

Auto-generated module relationship notes for Obsidian graph exploration.

## Snapshot

- Generated at: 2026-04-04T15:37:16.911215+00:00
- Modules: 60
- Directed edges: 133
- Modules in cycles: 4
- Intent registry loaded: yes
- Modules with module-level intent: 8
- Modules with namespace-level intent: 50
- Modules using default intent: 2

## Top Hotspots

| Rank | Module | Hotspot | In | Out | Cycle |
|---:|---|---:|---:|---:|---:|
| 1 | [robot_grasp.ui.runtime.physics.thread](modules/robot_grasp__ui__runtime__physics__thread.md) | 0.758333 | 1 | 10 | 0 |
| 2 | [robot_grasp.ui.dashboard.interaction.controls](modules/robot_grasp__ui__dashboard__interaction__controls.md) | 0.565374 | 3 | 12 | 0 |
| 3 | [robot_grasp.ui.dashboard.manager](modules/robot_grasp__ui__dashboard__manager.md) | 0.519044 | 1 | 9 | 0 |
| 4 | [robot_grasp.ui.runtime.physics.mixins.env](modules/robot_grasp__ui__runtime__physics__mixins__env.md) | 0.516264 | 2 | 9 | 0 |
| 5 | [robot_grasp.optimization.headless_runner](modules/robot_grasp__optimization__headless_runner.md) | 0.485639 | 2 | 9 | 0 |
| 6 | [robot_grasp.robotics.control.inference.actuator_limits](modules/robot_grasp__robotics__control__inference__actuator_limits.md) | 0.386364 | 7 | 2 | 1 |
| 7 | [robot_grasp.ui.runtime.shared.defaults](modules/robot_grasp__ui__runtime__shared__defaults.md) | 0.378661 | 22 | 2 | 0 |
| 8 | [robot_grasp.ui.dashboard.analysis.optimization](modules/robot_grasp__ui__dashboard__analysis__optimization.md) | 0.330868 | 3 | 8 | 0 |
| 9 | [robot_grasp.ui.runtime.app](modules/robot_grasp__ui__runtime__app.md) | 0.294185 | 1 | 4 | 0 |
| 10 | [robot_grasp.simulator.pinch_task](modules/robot_grasp__simulator__pinch_task.md) | 0.235335 | 2 | 4 | 0 |
| 11 | [robot_grasp.ui.dashboard.interaction.runtime](modules/robot_grasp__ui__dashboard__interaction__runtime.md) | 0.233626 | 2 | 5 | 0 |
| 12 | [robot_grasp.ui.runtime.physics.mixins.bootstrap](modules/robot_grasp__ui__runtime__physics__mixins__bootstrap.md) | 0.229900 | 2 | 5 | 0 |
| 13 | [run.architecture.profile_mpc_rate_horizon_speed](modules/run__architecture__profile_mpc_rate_horizon_speed.md) | 0.204167 | 0 | 5 | 0 |
| 14 | [run.architecture.profile_runtime_pipeline](modules/run__architecture__profile_runtime_pipeline.md) | 0.204167 | 0 | 5 | 0 |
| 15 | [run.architecture.profile_runtime_ui_coupling](modules/run__architecture__profile_runtime_ui_coupling.md) | 0.204167 | 0 | 5 | 0 |
| 16 | [robot_grasp.ui.runtime.physics.mixins.sensor](modules/robot_grasp__ui__runtime__physics__mixins__sensor.md) | 0.197294 | 2 | 4 | 0 |
| 17 | [robot_grasp.ui.runtime.shared.state](modules/robot_grasp__ui__runtime__shared__state.md) | 0.195448 | 1 | 4 | 0 |
| 18 | [robot_grasp.config.scenarios.runtime](modules/robot_grasp__config__scenarios__runtime.md) | 0.194563 | 1 | 4 | 0 |
| 19 | [robot_grasp.ui.runtime.physics.sensor_config](modules/robot_grasp__ui__runtime__physics__sensor_config.md) | 0.193087 | 1 | 4 | 0 |
| 20 | [robot_grasp.config.xml.tip_injection](modules/robot_grasp__config__xml__tip_injection.md) | 0.188654 | 1 | 3 | 0 |
| 21 | [robot_grasp.ui.dashboard.analysis.persistence](modules/robot_grasp__ui__dashboard__analysis__persistence.md) | 0.188106 | 2 | 4 | 0 |
| 22 | [robot_grasp.optimization.core.evolution](modules/robot_grasp__optimization__core__evolution.md) | 0.183246 | 3 | 4 | 0 |
| 23 | [robot_grasp.ui.dashboard.interaction.layout](modules/robot_grasp__ui__dashboard__interaction__layout.md) | 0.182572 | 2 | 4 | 0 |
| 24 | [robot_grasp.robotics.control.mpc](modules/robot_grasp__robotics__control__mpc.md) | 0.180880 | 2 | 2 | 1 |
| 25 | [robot_grasp.robotics.control.pid](modules/robot_grasp__robotics__control__pid.md) | 0.180880 | 2 | 2 | 1 |
| 26 | [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](modules/robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) | 0.180531 | 2 | 3 | 0 |
| 27 | [robot_grasp.robotics.sensing.factory](modules/robot_grasp__robotics__sensing__factory.md) | 0.177585 | 1 | 3 | 0 |
| 28 | [robot_grasp.robotics.robots.profiles](modules/robot_grasp__robotics__robots__profiles.md) | 0.166891 | 9 | 1 | 0 |
| 29 | [robot_grasp.ui.dashboard.analysis.plotting](modules/robot_grasp__ui__dashboard__analysis__plotting.md) | 0.165034 | 2 | 3 | 0 |
| 30 | [run.model_validation.train_a2_surrogate](modules/run__model_validation__train_a2_surrogate.md) | 0.162500 | 0 | 3 | 0 |

## Notes

- Per-module notes are generated under `60_code-map/modules/`.
- Intent registry: `module-intent-registry.json`.
- Regenerate with: `bash src/scripts/generate_obsidian_map.sh`.
- Re-run after meaningful architecture changes or large refactors.

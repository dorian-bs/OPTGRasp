---
type: code-map-index
status: generated
updated: 2026-04-06
tags: [architecture, code-map, obsidian, generated]
---

# App Development Code Map

Auto-generated module relationship notes for Obsidian graph exploration.

## Snapshot

- Generated at: 2026-04-06T23:39:31.881204+00:00
- Modules: 62
- Directed edges: 146
- Modules in cycles: 4
- Intent registry loaded: yes
- Modules with module-level intent: 8
- Modules with namespace-level intent: 52
- Modules using default intent: 2

## Top Hotspots

| Rank | Module | Hotspot | In | Out | Cycle |
|---:|---|---:|---:|---:|---:|
| 1 | [robot_grasp.ui.dashboard.analysis.optimization](modules/robot_grasp__ui__dashboard__analysis__optimization.md) | 0.725970 | 3 | 16 | 0 |
| 2 | [robot_grasp.ui.runtime.physics.thread](modules/robot_grasp__ui__runtime__physics__thread.md) | 0.705492 | 1 | 10 | 0 |
| 3 | [robot_grasp.ui.dashboard.manager](modules/robot_grasp__ui__dashboard__manager.md) | 0.592565 | 1 | 9 | 0 |
| 4 | [robot_grasp.optimization.headless_runner](modules/robot_grasp__optimization__headless_runner.md) | 0.544854 | 4 | 9 | 0 |
| 5 | [robot_grasp.ui.dashboard.interaction.controls](modules/robot_grasp__ui__dashboard__interaction__controls.md) | 0.524080 | 4 | 12 | 0 |
| 6 | [robot_grasp.ui.runtime.physics.mixins.env](modules/robot_grasp__ui__runtime__physics__mixins__env.md) | 0.445706 | 2 | 10 | 0 |
| 7 | [robot_grasp.robotics.control.inference.actuator_limits](modules/robot_grasp__robotics__control__inference__actuator_limits.md) | 0.390336 | 8 | 2 | 1 |
| 8 | [robot_grasp.ui.runtime.shared.defaults](modules/robot_grasp__ui__runtime__shared__defaults.md) | 0.363138 | 24 | 2 | 0 |
| 9 | [robot_grasp.ui.runtime.app](modules/robot_grasp__ui__runtime__app.md) | 0.281667 | 1 | 5 | 0 |
| 10 | [robot_grasp.robotics.control.mpc](modules/robot_grasp__robotics__control__mpc.md) | 0.224485 | 2 | 3 | 1 |
| 11 | [robot_grasp.ui.dashboard.interaction.runtime](modules/robot_grasp__ui__dashboard__interaction__runtime.md) | 0.203179 | 2 | 5 | 0 |
| 12 | [run.architecture.profile_max_timescale](modules/run__architecture__profile_max_timescale.md) | 0.193750 | 0 | 6 | 0 |
| 13 | [run.architecture.profile_unified](modules/run__architecture__profile_unified.md) | 0.193750 | 0 | 6 | 0 |
| 14 | [robot_grasp.ui.runtime.physics.mixins.bootstrap](modules/robot_grasp__ui__runtime__physics__mixins__bootstrap.md) | 0.191192 | 2 | 5 | 0 |
| 15 | [robot_grasp.config.xml.tip_injection](modules/robot_grasp__config__xml__tip_injection.md) | 0.180153 | 1 | 3 | 0 |
| 16 | [run.architecture.profile_mpc_rate_horizon_speed](modules/run__architecture__profile_mpc_rate_horizon_speed.md) | 0.178125 | 0 | 5 | 0 |
| 17 | [robot_grasp.simulator.pinch_task](modules/robot_grasp__simulator__pinch_task.md) | 0.176607 | 3 | 4 | 0 |
| 18 | [robot_grasp.ui.runtime.physics.mixins.sensor](modules/robot_grasp__ui__runtime__physics__mixins__sensor.md) | 0.169307 | 2 | 4 | 0 |
| 19 | [robot_grasp.ui.runtime.shared.state](modules/robot_grasp__ui__runtime__shared__state.md) | 0.168980 | 1 | 4 | 0 |
| 20 | [robot_grasp.robotics.control.pid](modules/robot_grasp__robotics__control__pid.md) | 0.165897 | 2 | 2 | 1 |
| 21 | [robot_grasp.ui.runtime.physics.sensor_config](modules/robot_grasp__ui__runtime__physics__sensor_config.md) | 0.165817 | 1 | 4 | 0 |
| 22 | [robot_grasp.robotics.sensing.factory](modules/robot_grasp__robotics__sensing__factory.md) | 0.165495 | 2 | 3 | 0 |
| 23 | [robot_grasp.ui.dashboard.analysis.persistence](modules/robot_grasp__ui__dashboard__analysis__persistence.md) | 0.163480 | 2 | 4 | 0 |
| 24 | [robot_grasp.config.scenarios.runtime](modules/robot_grasp__config__scenarios__runtime.md) | 0.162820 | 1 | 4 | 0 |
| 25 | [robot_grasp.ui.runtime.physics.mixins.control_lifecycle](modules/robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md) | 0.162498 | 2 | 3 | 0 |
| 26 | [robot_grasp.ui.dashboard.interaction.layout](modules/robot_grasp__ui__dashboard__interaction__layout.md) | 0.160817 | 2 | 4 | 0 |
| 27 | [robot_grasp.optimization.core.evolution](modules/robot_grasp__optimization__core__evolution.md) | 0.158627 | 3 | 4 | 0 |
| 28 | [robot_grasp.config.paths](modules/robot_grasp__config__paths.md) | 0.150000 | 18 | 0 | 0 |
| 29 | [robot_grasp.ui.dashboard.analysis.plotting](modules/robot_grasp__ui__dashboard__analysis__plotting.md) | 0.148181 | 2 | 3 | 0 |
| 30 | [run.architecture.profile_parallel_optimization](modules/run__architecture__profile_parallel_optimization.md) | 0.146875 | 0 | 3 | 0 |

## Notes

- Per-module notes are generated under `60_code-map/modules/`.
- Intent registry: `module-intent-registry.json`.
- Regenerate with: `bash src/scripts/generate_obsidian_map.sh`.
- Re-run after meaningful architecture changes or large refactors.

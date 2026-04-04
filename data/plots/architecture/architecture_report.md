# Codebase Interconnection Report

Generated (UTC): 2026-04-04T15:45:52.567259+00:00

## Scope

- Repository root: `/Users/dorianbesson/EDOC/OPT`
- Input roots: `src/robot_grasp, run`

## Summary

- Modules analyzed: **82**
- Internal directed edges: **210**
- Cyclic components (size > 1): **1**
- Modules in cycles: **6**
- Inter-community edges: **90**
- Community modularity: **0.488**

## Hotspot Modules (Highest Change-Amplification Risk)

| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | robot_grasp.ui.runtime.physics.thread | 1 | 10 | 0.0314 | 0.909 | 0 | 0.7583 |
| 2 | robot_grasp.ui.dashboard.interaction.controls | 3 | 12 | 0.0145 | 0.800 | 0 | 0.5654 |
| 3 | robot_grasp.ui.dashboard.manager | 1 | 9 | 0.0162 | 0.900 | 0 | 0.5190 |
| 4 | robot_grasp.ui.runtime.physics.mixins.env | 2 | 9 | 0.0159 | 0.818 | 0 | 0.5163 |
| 5 | robot_grasp.optimization.headless_runner | 2 | 9 | 0.0138 | 0.818 | 0 | 0.4856 |
| 6 | robot_grasp.ui.runtime.physics | 5 | 1 | 0.0270 | 0.167 | 0 | 0.4710 |
| 7 | robot_grasp.robotics.control | 4 | 4 | 0.0156 | 0.500 | 1 | 0.4433 |
| 8 | robot_grasp.robotics.control.inference.actuator_limits | 7 | 2 | 0.0146 | 0.222 | 1 | 0.3864 |
| 9 | robot_grasp.ui.runtime.shared.defaults | 22 | 2 | 0.0090 | 0.083 | 0 | 0.3787 |
| 10 | robot_grasp.ui.dashboard.analysis.optimization | 3 | 8 | 0.0045 | 0.727 | 0 | 0.3309 |
| 11 | robot_grasp.config.scenarios | 7 | 3 | 0.0108 | 0.300 | 0 | 0.3111 |
| 12 | robot_grasp.ui.runtime.app | 1 | 4 | 0.0085 | 0.800 | 0 | 0.2942 |

## Strongly Connected Components (Cycles)

- Cycle 1 (size 6): robot_grasp.robotics.control, robot_grasp.robotics.control.force_intent, robot_grasp.robotics.control.inference, robot_grasp.robotics.control.inference.actuator_limits, robot_grasp.robotics.control.mpc, robot_grasp.robotics.control.pid

## Suggested Refactor Priorities

1. Start with modules that are both high-betweenness and high out-degree; these propagate changes across the graph.
2. Break cycles before reorganizing APIs so dependency direction becomes enforceable.
3. Move cross-domain orchestration into thin integration layers, leaving domain modules inward-facing.
4. Re-run this analysis after each refactor batch and track hotspot score reduction.

## Generated Artifacts

- `nodes.csv`: Node metrics table
- `edges.csv`: Edge weights and call symbol hints
- `codebase_graph.graphml`: Import into Gephi/Cytoscape
- `codebase_graph.mmd`: Mermaid graph for markdown rendering
- `analysis_payload.json`: Full machine-readable graph + metrics

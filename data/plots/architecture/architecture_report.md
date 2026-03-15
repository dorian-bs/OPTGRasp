# Codebase Interconnection Report

Generated (UTC): 2026-03-15T12:14:48.424921+00:00

## Scope

- Repository root: `/Users/dorianbesson/EDOC/OPT`
- Input roots: `src/robot_grasp, run`

## Summary

- Modules analyzed: **62**
- Internal directed edges: **140**
- Cyclic components (size > 1): **1**
- Modules in cycles: **6**
- Inter-community edges: **71**
- Community modularity: **0.535**

## Hotspot Modules (Highest Change-Amplification Risk)

| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | robot_grasp.ui.runtime.physics.thread | 1 | 7 | 0.0219 | 0.875 | 0 | 0.7473 |
| 2 | robot_grasp.ui.dashboard.manager | 1 | 7 | 0.0211 | 0.875 | 0 | 0.7305 |
| 3 | robot_grasp.robotics.control | 4 | 4 | 0.0210 | 0.500 | 1 | 0.7040 |
| 4 | robot_grasp.ui.dashboard.mixins.controls | 2 | 9 | 0.0166 | 0.818 | 0 | 0.7024 |
| 5 | robot_grasp.ui.runtime.physics.mixins.env | 2 | 6 | 0.0130 | 0.750 | 0 | 0.5391 |
| 6 | robot_grasp.robotics.control.inference.actuator_limits | 3 | 2 | 0.0160 | 0.400 | 1 | 0.5203 |
| 7 | robot_grasp.ui.runtime.app | 1 | 4 | 0.0131 | 0.800 | 0 | 0.4754 |
| 8 | robot_grasp.ui.runtime.shared.defaults | 13 | 2 | 0.0097 | 0.133 | 0 | 0.4677 |
| 9 | robot_grasp.config.scenarios | 5 | 3 | 0.0123 | 0.375 | 0 | 0.4498 |
| 10 | robot_grasp.ui.runtime.physics.mixins.bootstrap | 2 | 5 | 0.0084 | 0.714 | 0 | 0.4134 |
| 11 | robot_grasp.ui.dashboard | 2 | 1 | 0.0143 | 0.333 | 0 | 0.3850 |
| 12 | robot_grasp.ui.runtime.physics | 1 | 1 | 0.0129 | 0.500 | 0 | 0.3583 |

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

# Codebase Interconnection Report

Generated (UTC): 2026-04-02T09:00:59.004374+00:00

## Scope

- Repository root: `/Users/dorianbesson/EDOC/OPT`
- Input roots: `src/robot_grasp, run`

## Summary

- Modules analyzed: **66**
- Internal directed edges: **167**
- Cyclic components (size > 1): **1**
- Modules in cycles: **6**
- Inter-community edges: **87**
- Community modularity: **0.477**

## Hotspot Modules (Highest Change-Amplification Risk)

| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | robot_grasp.ui.runtime.physics.thread | 1 | 10 | 0.0316 | 0.909 | 0 | 0.8027 |
| 2 | robot_grasp.ui.runtime.physics.mixins.env | 2 | 9 | 0.0184 | 0.818 | 0 | 0.5930 |
| 3 | robot_grasp.ui.dashboard.mixins.controls | 3 | 9 | 0.0180 | 0.750 | 0 | 0.5917 |
| 4 | robot_grasp.ui.dashboard.manager | 1 | 9 | 0.0186 | 0.900 | 0 | 0.5915 |
| 5 | robot_grasp.optimization.headless_runner | 2 | 8 | 0.0202 | 0.800 | 0 | 0.5913 |
| 6 | robot_grasp.robotics.control | 4 | 4 | 0.0214 | 0.500 | 1 | 0.5520 |
| 7 | robot_grasp.robotics.control.inference.actuator_limits | 4 | 2 | 0.0184 | 0.333 | 1 | 0.4431 |
| 8 | robot_grasp.ui.runtime.physics | 2 | 1 | 0.0244 | 0.333 | 0 | 0.4291 |
| 9 | robot_grasp.ui.runtime.shared.defaults | 17 | 2 | 0.0103 | 0.105 | 0 | 0.4075 |
| 10 | robot_grasp.config.scenarios | 7 | 3 | 0.0135 | 0.300 | 0 | 0.3792 |
| 11 | robot_grasp.ui.runtime.app | 1 | 4 | 0.0118 | 0.800 | 0 | 0.3597 |
| 12 | robot_grasp.robotics.control.inference | 1 | 2 | 0.0070 | 0.667 | 1 | 0.2778 |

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

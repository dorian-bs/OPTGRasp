# Codebase Interconnection Report

Generated (UTC): 2026-03-13T22:40:57.118863+00:00

## Scope

- Repository root: `/Users/dorianbesson/EDOC/OPT`
- Input roots: `src/robot_grasp, run`

## Summary

- Modules analyzed: **64**
- Internal directed edges: **92**
- Cyclic components (size > 1): **0**
- Modules in cycles: **0**
- Inter-community edges: **31**
- Community modularity: **0.685**

## Hotspot Modules (Highest Change-Amplification Risk)

| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | robot_grasp.ui.runtime.shared | 12 | 1 | 0.0028 | 0.077 | 0 | 0.6197 |
| 2 | robot_grasp.robotics.robots.profiles | 7 | 1 | 0.0033 | 0.125 | 0 | 0.6104 |
| 3 | robot_grasp.config.scenarios | 5 | 1 | 0.0026 | 0.167 | 0 | 0.4774 |
| 4 | robot_grasp.config.xml.parser | 5 | 1 | 0.0026 | 0.167 | 0 | 0.4774 |
| 5 | robot_grasp.ui.runtime.physics.thread | 0 | 8 | 0.0000 | 1.000 | 0 | 0.3500 |
| 6 | robot_grasp.config | 2 | 1 | 0.0018 | 0.333 | 0 | 0.3402 |
| 7 | robot_grasp.ui.dashboard.mixins.controls | 0 | 7 | 0.0000 | 1.000 | 0 | 0.3187 |
| 8 | robot_grasp.ui.dashboard | 2 | 1 | 0.0015 | 0.333 | 0 | 0.3056 |
| 9 | robot_grasp.ui.runtime.physics.sensor_config | 1 | 3 | 0.0008 | 0.750 | 0 | 0.2893 |
| 10 | robot_grasp.ui.runtime.physics.mixins.env | 0 | 6 | 0.0000 | 1.000 | 0 | 0.2875 |
| 11 | robot_grasp.ui.dashboard.mixins.runtime | 0 | 5 | 0.0000 | 1.000 | 0 | 0.2562 |
| 12 | robot_grasp.config.pinch_task | 1 | 2 | 0.0008 | 0.667 | 0 | 0.2497 |

## Strongly Connected Components (Cycles)

- No multi-module cycles detected.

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

# Codebase Interconnection Report

Generated (UTC): 2026-03-14T10:15:51.473756+00:00

## Scope

- Repository root: `/Users/dorianbesson/EDOC/OPT`
- Input roots: `src/robot_grasp, run`

## Summary

- Modules analyzed: **65**
- Internal directed edges: **124**
- Cyclic components (size > 1): **0**
- Modules in cycles: **0**
- Inter-community edges: **47**
- Community modularity: **0.590**

## Hotspot Modules (Highest Change-Amplification Risk)

| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | robot_grasp.ui.runtime.physics.thread | 1 | 7 | 0.0189 | 0.875 | 0 | 0.8029 |
| 2 | robot_grasp.ui.dashboard.manager | 1 | 7 | 0.0144 | 0.875 | 0 | 0.6948 |
| 3 | robot_grasp.ui.runtime.physics.mixins.env | 2 | 6 | 0.0110 | 0.750 | 0 | 0.5806 |
| 4 | robot_grasp.ui.dashboard.mixins.controls | 2 | 7 | 0.0085 | 0.778 | 0 | 0.5605 |
| 5 | robot_grasp.ui.runtime.app | 1 | 4 | 0.0107 | 0.800 | 0 | 0.4917 |
| 6 | robot_grasp.config.scenarios | 5 | 3 | 0.0112 | 0.375 | 0 | 0.4869 |
| 7 | robot_grasp.ui.runtime.physics.mixins.bootstrap | 2 | 5 | 0.0075 | 0.714 | 0 | 0.4598 |
| 8 | robot_grasp.ui.runtime.physics | 1 | 1 | 0.0122 | 0.500 | 0 | 0.3919 |
| 9 | robot_grasp.ui.dashboard.mixins.runtime | 2 | 5 | 0.0035 | 0.714 | 0 | 0.3648 |
| 10 | robot_grasp.ui.dashboard | 2 | 1 | 0.0104 | 0.333 | 0 | 0.3474 |
| 11 | robot_grasp.ui.dashboard.mixins | 0 | 6 | 0.0000 | 1.000 | 0 | 0.3143 |
| 12 | robot_grasp.ui.runtime.physics.mixins | 0 | 6 | 0.0000 | 1.000 | 0 | 0.3143 |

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

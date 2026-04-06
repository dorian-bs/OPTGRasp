# Codebase Interconnection Report

Generated (UTC): 2026-04-06T23:39:39.489040+00:00

## Scope

- Repository root: `/Users/dorianbesson/EDOC/OPT`
- Input roots: `src/robot_grasp, run`

## Summary

- Modules analyzed: **84**
- Internal directed edges: **226**
- Cyclic components (size > 1): **1**
- Modules in cycles: **6**
- Inter-community edges: **97**
- Community modularity: **0.473**

## Hotspot Modules (Highest Change-Amplification Risk)

| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | robot_grasp.ui.dashboard.analysis.optimization | 3 | 16 | 0.0270 | 0.842 | 0 | 0.7260 |
| 2 | robot_grasp.ui.runtime.physics.thread | 1 | 10 | 0.0331 | 0.909 | 0 | 0.7055 |
| 3 | robot_grasp.ui.dashboard.manager | 1 | 9 | 0.0260 | 0.900 | 0 | 0.5926 |
| 4 | robot_grasp.optimization.headless_runner | 4 | 9 | 0.0222 | 0.692 | 0 | 0.5449 |
| 5 | robot_grasp.ui.dashboard.interaction.controls | 4 | 12 | 0.0168 | 0.750 | 0 | 0.5241 |
| 6 | robot_grasp.ui.runtime.physics | 6 | 1 | 0.0299 | 0.143 | 0 | 0.4860 |
| 7 | robot_grasp.ui.runtime.physics.mixins.env | 2 | 10 | 0.0139 | 0.833 | 0 | 0.4457 |
| 8 | robot_grasp.robotics.control | 4 | 4 | 0.0172 | 0.500 | 1 | 0.4296 |
| 9 | robot_grasp.robotics.control.inference.actuator_limits | 8 | 2 | 0.0164 | 0.200 | 1 | 0.3903 |
| 10 | robot_grasp.ui.runtime.shared.defaults | 24 | 2 | 0.0091 | 0.077 | 0 | 0.3631 |
| 11 | robot_grasp.ui.dashboard | 3 | 1 | 0.0184 | 0.250 | 0 | 0.3153 |
| 12 | robot_grasp.ui.runtime.app | 1 | 5 | 0.0082 | 0.833 | 0 | 0.2817 |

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

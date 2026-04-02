# Codebase Graph Analysis

Use this workflow to measure coupling, spot dependency risks, and prioritize refactors with evidence instead of guesswork.

**Navigation:** [Home](../../README.md) · [Getting Started](../getting-started.md) · [Architecture](../simulator-architecture.md) · [Control + Onboarding](../control-and-robot-onboarding.md) · [Sensor Modeling](../sensor-modeling.md) · [Control Modeling](../control-modeling.md) · [Collaboration](../collaboration-playbook.md) · [Paper Summary](../paper-summary-hardman-2025.md) · [Graph Analysis](./codebase-graph-analysis.md) · [Modularization](./modularization-program.md) · [N1 Equations](./n1-equation-sheet.md)

## Why run it

The architecture graph helps you:

- identify tightly coupled modules
- detect cyclic dependencies early
- rank modules by change-amplification risk
- guide modularization with measurable deltas

## What is analyzed

The analyzer scans Python modules in selected roots and extracts:

- internal import dependencies
- best-effort static cross-file call relationships

Default roots:

- `src/robot_grasp`
- `run`

## Run

From repository root:

```bash
python run/architecture/analyze_codebase_graph.py \
  --repo-root . \
  --roots src/robot_grasp run \
  --output-dir .artifacts/architecture
```

Optional:

- `--top-edges 140` controls how many strongest edges are included in Mermaid output.

## Outputs

All outputs are written to `.artifacts/architecture` by default:

- `nodes.csv`: per-module metrics (in/out degree, weighted degree, betweenness, pagerank, instability, cycle membership, hotspot)
- `edges.csv`: directed edges with import count, call count, weight, and top symbol hints
- `codebase_graph.graphml`: graph for Gephi/Cytoscape
- `codebase_graph.mmd`: Mermaid text graph
- `analysis_payload.json`: machine-readable payload
- `architecture_report.md`: human-readable hotspot and cycle summary

## Reading the metrics

- In-degree (Ca): how many internal modules depend on this module
- Out-degree (Ce): how many internal modules this module depends on
- Instability: $I = Ce / (Ca + Ce)$
- Betweenness: how often a module is on shortest paths across modules
- SCC/cycle membership: whether module participates in strongly connected components
- Hotspot score: composite risk signal for refactor prioritization

## Practical refactor loop

1. Take top hotspots from `architecture_report.md`.
2. Break largest cycles first.
3. Replace hidden coupling with explicit interfaces.
4. Keep orchestration in thin integration layers.
5. Re-run analysis and compare deltas after each batch.

## Notes

- Call graph extraction is static and best-effort; dynamic dispatch may be under-counted.
- Import graph remains the most reliable dependency-direction signal.

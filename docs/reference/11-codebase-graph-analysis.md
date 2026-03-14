# 11 - Codebase Graph Analysis

This guide provides a reproducible workflow to quantify interconnections in the codebase and identify refactor priorities.

## Purpose

The architecture graph helps you:
- See where modules are tightly coupled.
- Detect cyclic dependencies that make changes expensive.
- Rank modules by change-amplification risk.
- Guide a clean split into stable, maintainable domains.

## What Is Analyzed

The script scans Python modules in selected roots and extracts:
- Internal import dependencies.
- Best-effort static cross-file function call relationships.

Default roots are:
- `src/robot_grasp`
- `run`

## Run

From repository root:

```bash
python run/architecture/analyze_codebase_graph.py \
  --repo-root . \
  --roots src/robot_grasp run \
  --output-dir data/plots/architecture
```

Optional flags:
- `--top-edges 140`: Number of strongest edges to include in Mermaid output.

## Output Files

All outputs are written to `data/plots/architecture`:

- `nodes.csv`
  - Per-module metrics: in/out degree, weighted degree, betweenness, pagerank, instability, cycle membership, hotspot score.
- `edges.csv`
  - Directed edges with import count, call count, total weight, and top call symbol hints.
- `codebase_graph.graphml`
  - Open in Gephi/Cytoscape for interactive graph exploration and clustering.
- `codebase_graph.mmd`
  - Mermaid graph text for Markdown rendering.
- `analysis_payload.json`
  - Full machine-readable graph and metrics payload for further automation/LLM processing.
- `architecture_report.md`
  - Executive report with hotspot ranking, cycle summary, and refactor priorities.

## Metric Interpretation

- **In-degree (Ca)**
  - How many internal modules depend on this module.
  - High values suggest API stability is critical.

- **Out-degree (Ce)**
  - How many internal modules this module depends on.
  - High values suggest orchestration complexity and change propagation risk.

- **Instability**
  - $I = Ce / (Ca + Ce)$
  - Near 1.0 means highly dependent on others (less stable).
  - Near 0.0 means depended-on by others (more stable/core).

- **Betweenness centrality**
  - Measures how often a module lies on shortest paths between other modules.
  - High values indicate architectural bottlenecks.

- **Strongly connected components (cycles)**
  - Any multi-module SCC indicates cyclic dependencies.
  - Cycle breaking is usually the first refactor priority.

- **Hotspot score**
  - Composite risk metric combining betweenness, in/out degree, instability, and cycle penalty.
  - Used for ranking refactor targets.

## Professional Refactor Workflow

1. Identify top hotspot modules from `architecture_report.md`.
2. Break largest cycles first.
3. Introduce explicit interfaces for cross-domain interactions.
4. Move orchestration to thin integration layers.
5. Re-run analysis and verify hotspot/cycle reduction after each refactor batch.

## Notes

- Call graph extraction is static best-effort and may miss dynamic dispatch patterns.
- Import graph remains reliable for architectural dependency direction.

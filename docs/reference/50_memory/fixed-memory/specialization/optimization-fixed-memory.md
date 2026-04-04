---
type: memory
memory-class: fixed
specialization: optimization
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: .github/agents/optimization.agent.md,docs/reference/60_code-map/module-intent-registry.json
tags: [memory, fixed, optimization, reproducibility]
---

# Optimization Fixed Memory

## Canonical Guidance

- Keep candidate sampling, normalization, and scenario selection deterministic under fixed configuration.
- Preserve result and progress payload schemas unless they are intentionally versioned.
- Keep headless and UI-backed evaluation semantics aligned unless the split is explicit and justified.
- Treat worker safety, preview policy, and artifact compatibility as contract-bearing behavior.

## Update Triggers

- result schema changes
- sampling or normalization semantics change
- worker-thread or preview-policy behavior changes

## Validation Backing

- `src/tests/test_optimization_runtime_speed_scale.py`
- `src/tests/test_optimization_scale_normalization.py`
- `src/tests/test_optimization_evolution_plot_data.py`

## Data And Storage Implications

- Fixed optimization guidance should describe durable search and artifact contracts; run-specific metric narratives belong in dated reviews or result artifacts.
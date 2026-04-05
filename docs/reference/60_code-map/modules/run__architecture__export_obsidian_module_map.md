---
type: code-map-module
module: run.architecture.export_obsidian_module_map
source_path: run/architecture/export_obsidian_module_map.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.000000
instability: 0.000000
in_cycle: 0
intent_source: module
sim_to_real_impact: tooling
change_risk: low
---

# run.architecture.export_obsidian_module_map

- Source file: `run/architecture/export_obsidian_module_map.py`
- In degree: 0
- Out degree: 0
- Hotspot score: 0.000000
- Instability: 0.000000

## Module Intent

- Role: Obsidian module-note generator
- Why this module exists: Exports architecture graph into markdown notes for fast LLM navigation and impact analysis.
- Sim-to-real impact: tooling
- Change risk: low
- Intent source: module (run.architecture.export_obsidian_module_map)

### LLM Guardrails

- Preserve deterministic output ordering for review-friendly diffs.
- Maintain note schema stability for Dataview and downstream prompts.

### Primary Tests

- None

## Imports

- None

## Imported By

- None

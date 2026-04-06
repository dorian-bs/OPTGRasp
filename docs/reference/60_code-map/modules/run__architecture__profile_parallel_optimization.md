---
type: code-map-module
module: run.architecture.profile_parallel_optimization
source_path: run/architecture/profile_parallel_optimization.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.146875
instability: 1.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: tooling
change_risk: low
---

# run.architecture.profile_parallel_optimization

- Source file: `run/architecture/profile_parallel_optimization.py`
- In degree: 0
- Out degree: 3
- Hotspot score: 0.146875
- Instability: 1.000000

## Module Intent

- Role: Architecture analysis and code-map tooling
- Why this module exists: Maintains machine-readable dependency maps that accelerate LLM navigation and refactor safety.
- Sim-to-real impact: tooling
- Change risk: low
- Intent source: namespace (run.architecture.*)

### LLM Guardrails

- Prefer deterministic outputs to reduce diff noise.
- Keep generated artifacts stable and script-driven.

### Primary Tests

- None

## Imports

- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 4; imports 2; calls 2; symbols: run_headless_optimization_batch;discover_optimizable_xmls)
- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 3; imports 1; calls 2; symbols: optimization_preferences_defaults;canonical_optimization_fidelity_profile)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 1; imports 1; calls 0)

## Imported By

- None

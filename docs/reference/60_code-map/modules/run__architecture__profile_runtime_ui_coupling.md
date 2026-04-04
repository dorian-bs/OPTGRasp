---
type: code-map-module
module: run.architecture.profile_runtime_ui_coupling
source_path: run/architecture/profile_runtime_ui_coupling.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.204167
instability: 1.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: tooling
change_risk: low
---

# run.architecture.profile_runtime_ui_coupling

- Source file: `run/architecture/profile_runtime_ui_coupling.py`
- In degree: 0
- Out degree: 5
- Hotspot score: 0.204167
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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 3; imports 1; calls 2; symbols: canonical_optimization_fidelity_profile)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 2; imports 1; calls 1; symbols: rglob)
- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 2; imports 1; calls 1; symbols: infer_lift_target_bounds)

## Imported By

- None

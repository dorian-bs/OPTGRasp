---
type: code-map-module
module: run.architecture.profile_unified
source_path: run/architecture/profile_unified.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.193750
instability: 1.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: tooling
change_risk: low
---

# run.architecture.profile_unified

- Source file: `run/architecture/profile_unified.py`
- In degree: 0
- Out degree: 6
- Hotspot score: 0.193750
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

- [robot_grasp.ui.runtime.shared.defaults](robot_grasp__ui__runtime__shared__defaults.md) (weight 4; imports 1; calls 3; symbols: canonical_optimization_fidelity_profile)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 3; imports 2; calls 1; symbols: rglob)
- [robot_grasp.robotics.control.inference.actuator_limits](robot_grasp__robotics__control__inference__actuator_limits.md) (weight 3; imports 1; calls 2; symbols: infer_lift_target_bounds)

## Imported By

- None

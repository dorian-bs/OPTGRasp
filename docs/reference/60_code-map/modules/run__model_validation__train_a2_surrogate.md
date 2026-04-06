---
type: code-map-module
module: run.model_validation.train_a2_surrogate
source_path: run/model_validation/train_a2_surrogate.py
generated_at: 2026-04-06T23:39:31.881204+00:00
hotspot_score: 0.146875
instability: 1.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: high
change_risk: medium
---

# run.model_validation.train_a2_surrogate

- Source file: `run/model_validation/train_a2_surrogate.py`
- In degree: 0
- Out degree: 3
- Hotspot score: 0.146875
- Instability: 1.000000

## Module Intent

- Role: Model-training and validation scripts
- Why this module exists: Produces calibration artifacts and validation reports used by modeled sensor families.
- Sim-to-real impact: high
- Change risk: medium
- Intent source: namespace (run.model_validation.*)

### LLM Guardrails

- Keep artifact schema explicit and reproducible.
- Log data paths and model hyperparameters for traceability.

### Primary Tests

- None

## Imports

- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 5; imports 2; calls 3; symbols: log_event;configure_runtime_logging)
- [robot_grasp.config.paths](robot_grasp__config__paths.md) (weight 3; imports 3; calls 0)

## Imported By

- None

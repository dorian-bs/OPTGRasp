---
type: code-map-module
module: run.optimization.run_headless_optimization
source_path: run/optimization/run_headless_optimization.py
generated_at: 2026-04-04T11:28:15.006839+00:00
hotspot_score: 0.141667
instability: 1.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# run.optimization.run_headless_optimization

- Source file: `run/optimization/run_headless_optimization.py`
- In degree: 0
- Out degree: 2
- Hotspot score: 0.141667
- Instability: 1.000000

## Module Intent

- Role: Headless optimization entrypoint
- Why this module exists: Runs optimization batches without UI rendering for reproducible offline sweeps.
- Sim-to-real impact: supporting
- Change risk: medium
- Intent source: namespace (run.optimization.*)

### LLM Guardrails

- Preserve CLI argument behavior and JSON result contract.
- Emit progress in deterministic schema for automation consumers.

### Primary Tests

- src/tests/test_optimization_runtime_speed_scale.py

## Imports

- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 6; imports 2; calls 4; symbols: log_event;configure_runtime_logging)
- [robot_grasp.optimization.headless_runner](robot_grasp__optimization__headless_runner.md) (weight 4; imports 2; calls 2; symbols: run_headless_optimization_batch;discover_optimizable_xmls)

## Imported By

- None

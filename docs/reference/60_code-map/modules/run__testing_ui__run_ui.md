---
type: code-map-module
module: run.testing_ui.run_ui
source_path: run/testing_ui/run_ui.py
generated_at: 2026-04-05T09:43:49.043823+00:00
hotspot_score: 0.141667
instability: 1.000000
in_cycle: 0
intent_source: namespace
sim_to_real_impact: supporting
change_risk: medium
---

# run.testing_ui.run_ui

- Source file: `run/testing_ui/run_ui.py`
- In degree: 0
- Out degree: 2
- Hotspot score: 0.141667
- Instability: 1.000000

## Module Intent

- Role: Interactive runtime launcher
- Why this module exists: Bootstraps user-facing simulator session with UI plus physics worker.
- Sim-to-real impact: supporting
- Change risk: medium
- Intent source: namespace (run.testing_ui.*)

### LLM Guardrails

- Keep startup deterministic and logging initialized before runtime boot.
- Avoid side effects that alter default startup profile resolution.

### Primary Tests

- None

## Imports

- [robot_grasp.config.runtime_logging](robot_grasp__config__runtime_logging.md) (weight 4; imports 2; calls 2; symbols: configure_runtime_logging;log_event)
- [robot_grasp.ui.runtime.app](robot_grasp__ui__runtime__app.md) (weight 2; imports 1; calls 1; symbols: run_interactive_ui)

## Imported By

- None

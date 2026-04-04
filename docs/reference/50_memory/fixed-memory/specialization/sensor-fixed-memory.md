---
type: memory
memory-class: fixed
specialization: sensor
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: .github/agents/sensor.agent.md,docs/reference/60_code-map/module-intent-registry.json
tags: [memory, fixed, sensor, realism]
---

# Sensor Fixed Memory

## Canonical Guidance

- Favor empirically grounded behavior over idealized shortcuts.
- Keep fallback-to-ideal behavior explicit, observable, and test-covered.
- Preserve saturation, clipping, sign, and bounds handling as contract-bearing behavior.
- Keep surrogate or learned-model artifact resolution deterministic and traceable.

## Update Triggers

- sensor-family routing changes
- calibration, fallback, or saturation rules change
- artifact-loading or strict-mode behavior changes

## Validation Backing

- `src/tests/test_sensor_families.py`
- `src/tests/test_sensor_model_fallbacks.py`
- `src/tests/test_pinch_task_xml_paths.py`

## Data And Storage Implications

- Stable sensor-family guidance belongs here; empirical campaign specifics and one-off calibration discoveries belong in evolving memory or review notes until they become durable.
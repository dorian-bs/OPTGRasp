---
type: skill
status: active
updated: 2026-04-07
version: 1.0
tags: [skill, realism, determinism, risk]
name: "Sim Realism Risk Triage"
description: "Classify potential sim-to-real regressions and deterministic runtime risks before code changes are finalized."
inputs: [proposed_behavior_changes]
outputs: [risk_matrix, blockers, required_tests]
trigger-patterns: ["sensor", "controller", "simulator", "fallback", "bounded output"]
---

Treat realism and determinism regressions as first-class release blockers.

## Risk Matrix

1. Critical: control bounds/fallback changes, sensor physics changes, reset semantics, scenario sync.
2. High: shared-state lock semantics, controller cadence, XML loading behavior.
3. Medium: optimization schema changes, UI controls affecting runtime configuration.
4. Low: documentation-only and indexing-only edits.

## Decision Contract

- Critical and high risks require targeted tests before merge.
- Any convenience-driven relaxation of realism constraints is rejected.

## Example

Input:
- proposed_behavior_changes: ["Reduce sensor sampling rate from 1kHz to 500Hz for speed"]

Output:
- risk_matrix: [{finding: "Sensor sampling rate reduction", severity: CRITICAL, category: realism}]
- blockers: ["Halving sensor rate degrades sim-to-real transfer fidelity"]
- required_tests: ["python -m pytest src/tests/test_sensor_physics_models.py -q"]

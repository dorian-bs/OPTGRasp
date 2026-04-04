---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, sensing, realism, implementation]
name: "Implement Sensor Realism Update"
description: "Implement sensor behavior changes with explicit calibration, saturation, and fallback semantics."
argument-hint: "Approved sensor plan and implementation constraints."
agent: "Sensor Realism Specialist"
campaign: "sensor-realism"
phase: "implement"
---

Implement the approved sensor realism update.

Input:

{{input}}

Execution requirements:

1. Preserve deterministic behavior under fixed seed and scenario.
2. Keep sensor bounds and saturation semantics explicit.
3. Keep fallback-to-ideal behavior explicit and observable.
4. Avoid hidden coercion or compatibility shims.
5. Run focused sensing and integration tests.

Output format:

1. Change summary.
2. Realism constraints preserved.
3. Validation outcomes.
4. Remaining follow-ups.

---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, sensor, realism]
name: "Generate Sensor Realism Review"
description: "Review sensor-family realism, fallback behavior, and calibration assumptions, then generate a dated report under docs/reference/30_reviews/sensor-realism."
argument-hint: "Sensor families in scope, empirical references, and strictness for fallback and saturation checks."
agent: "Sensor Realism Specialist"
campaign: "periodic-reviews"
phase: "sensor-realism"
---

Generate a sensor realism review for OPT.

Input:

{{input}}

Execution requirements:

1. Audit family routing, calibration assumptions, saturation limits, and fallback semantics.
2. Compare modeled behavior contracts against documented benchmark intent and empirical constraints.
3. Run sensor-focused validation suites and report exact outcomes.
4. Produce a new report file at:
   - `docs/reference/30_reviews/sensor-realism/sensor-realism-review-YYYY-MM-DD.md`

Output format:

1. Sensor families reviewed.
2. Findings by severity.
3. Realism and fallback risk matrix.
4. Proposed model and validation improvements.
5. Validation outcomes.

---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, sensing, realism, planning]
name: "Plan Sensor Realism Update"
description: "Plan sensor-model updates grounded in empirical behavior and explicit fallback contracts."
argument-hint: "Target sensor family, touched files, and expected behavior changes."
agent: "Sensor Realism Specialist"
campaign: "sensor-realism"
phase: "plan"
---

Plan a sensor realism update in OPT.

Input:

{{input}}

Execution requirements:

1. Identify touched sensor families and impacted modules.
2. Separate empirical requirements from convenience assumptions.
3. Define bounded outputs and fallback expectations.
4. Propose minimal implementation batches with focused tests.
5. Flag sim-to-real regression risks before coding.

Output format:

1. Plan summary.
2. Empirical behavior checklist.
3. Risk assessment.
4. Batch plan with tests.

---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, optimization, validation, planning]
name: "Plan Optimization Validation Change"
description: "Plan optimization-loop or validation-pipeline changes with reproducibility, schema stability, and runtime safety checks."
argument-hint: "Goal, touched optimization modules, and acceptance criteria."
agent: "Optimization Validation Specialist"
campaign: "optimization-validation"
phase: "plan"
---

Plan an optimization or validation pipeline change in OPT.

Input:

{{input}}

Execution requirements:

1. Identify touched optimization and scenario contracts.
2. Define reproducibility and schema invariants.
3. Build minimal implementation batches with focused tests.
4. Flag risks to runtime speed scaling and sampling determinism.

Output format:

1. Plan summary.
2. Contract checklist.
3. Risk matrix.
4. Batch plan and validation commands.

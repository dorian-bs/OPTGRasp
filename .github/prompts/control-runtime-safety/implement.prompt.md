---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, control, runtime, implementation]
name: "Implement Control Runtime Change"
description: "Execute a control/runtime change with deterministic safeguards, bounded outputs, fallback visibility, and focused validation."
argument-hint: "Approved triage summary plus implementation scope."
agent: "Control Runtime Safety Specialist"
campaign: "control-runtime-safety"
phase: "implement"
---

Implement the approved control/runtime change.

Input:

{{input}}

Execution requirements:

1. Keep control outputs bounded and fallback semantics explicit.
2. Preserve controller cadence and deterministic reset behavior.
3. Keep runtime logging structured for new critical paths.
4. Apply smallest coherent edit batch.
5. Run focused runtime/control tests and report outcomes.

Output format:

1. Change summary.
2. Safety invariants preserved.
3. Validation results.
4. Residual risks.

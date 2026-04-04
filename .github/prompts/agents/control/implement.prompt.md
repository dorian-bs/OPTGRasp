---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, control, implementation]
name: "Implement Control Change"
description: "Execute a control change with deterministic safeguards, bounded outputs, fallback visibility, and focused validation."
argument-hint: "Approved triage summary plus implementation scope."
agent: "Control"
campaign: "control"
phase: "implement"
---

Implement the approved control change.

Input:

{{input}}

Execution requirements:

1. Keep control outputs bounded and fallback semantics explicit.
2. Preserve controller cadence and deterministic reset behavior.
3. Keep runtime logging structured for new critical paths.
4. Allow intentional behavior changes or regressions only when explicitly documented, directionally aligned, and validated.
5. Apply smallest coherent edit batch and run focused controller tests.

Output format:

1. Change summary.
2. Safety invariants preserved.
3. Intentional behavior-change record (if any).
4. Validation results.
5. Residual risks.

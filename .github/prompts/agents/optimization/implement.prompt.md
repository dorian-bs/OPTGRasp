---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, optimization, validation, implementation]
name: "Implement Optimization Validation Change"
description: "Implement optimization and model-validation changes while preserving deterministic sampling and stable result contracts."
argument-hint: "Approved optimization plan and implementation scope."
agent: "Optimization"
campaign: "optimization"
phase: "implement"
---

Implement the approved optimization or validation change.

Input:

{{input}}

Execution requirements:

1. Preserve deterministic scenario sampling and runtime speed-scale behavior.
2. Keep result schemas explicit and backwards-safe when required.
3. Keep worker-thread safety for UI-coupled optimization paths.
4. Allow intentional behavior changes or regressions only when explicitly documented, directionally aligned, and validated.
5. Run focused optimization tests.

Output format:

1. Change summary.
2. Contract preservation report.
3. Intentional behavior-change record (if any).
4. Validation outcomes.
5. Residual risks.

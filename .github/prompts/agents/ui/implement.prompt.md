---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, ui, shared-state, implementation]
name: "Implement UI Shared-State Change"
description: "Implement UI/shared-state updates while preserving lock semantics, thread boundaries, and deterministic write contracts."
argument-hint: "Approved review output and implementation scope."
agent: "UI"
campaign: "ui"
phase: "implement"
---

Implement the approved UI/shared-state change.

Input:

{{input}}

Execution requirements:

1. Preserve lock-safe shared-state access and naming contracts.
2. Avoid worker-thread DearPyGui item API calls.
3. Keep persistence schema changes explicit and versioned.
4. Allow intentional behavior changes or regressions only when explicitly documented, directionally aligned, and validated.
5. Run focused UI/shared-state tests.

Output format:

1. Change summary.
2. Thread-safety guarantees.
3. Intentional behavior-change record (if any).
4. Validation outcomes.
5. Residual risks.

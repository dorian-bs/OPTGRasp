---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, runtime, implementation]
name: "Implement Runtime Change"
description: "Implement runtime-loop and simulator changes while preserving deterministic contracts and explicit safety semantics."
argument-hint: "Approved triage summary plus implementation scope."
agent: "Runtime"
campaign: "runtime"
phase: "implement"
---

Implement the approved runtime change.

Input:

{{input}}

Execution requirements:

1. Preserve deterministic cadence, reset lifecycle behavior, and thread-safe SharedState boundaries.
2. Keep control handoff semantics explicit and bounded.
3. Keep runtime logging structured for new critical paths.
4. Allow intentional behavior changes or regressions only when explicitly documented, directionally aligned, and validated.
5. Run focused runtime and integration tests and report exact outcomes.

Output format:

1. Change summary.
2. Runtime invariants preserved.
3. Intentional behavior-change record (if any).
4. Validation results.
5. Residual risks.

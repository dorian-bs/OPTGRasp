---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, runtime, triage]
name: "Runtime Triage"
description: "Classify runtime-loop and simulator integration risk before implementation and produce a focused validation route."
argument-hint: "Task objective, touched runtime paths, and risk tolerance."
agent: "Runtime"
campaign: "runtime"
phase: "triage"
---

Triage a runtime task in OPT before implementation.

Input:

{{input}}

Execution requirements:

1. Map touched runtime modules to module-intent guardrails.
2. Classify risk (critical/high/medium/low) with rationale.
3. List invariants that must remain stable (cadence, reset determinism, thread contracts, bounded control handoff).
4. Mark any expected behavior changes or regressions as explicit and intentional, including why they align with project direction.
5. Route focused runtime and integration tests.

Output format:

1. Triage summary.
2. Risk matrix.
3. Invariants and intentional behavior-change checklist.
4. Proposed edit batch.
5. Validation command list.

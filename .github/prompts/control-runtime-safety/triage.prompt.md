---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, control, runtime, triage]
name: "Control Runtime Triage"
description: "Classify control/runtime change risk, touched invariants, and focused validation requirements before implementation."
argument-hint: "Task objective, touched control/runtime paths, and risk tolerance."
agent: "Control Runtime Safety Specialist"
campaign: "control-runtime-safety"
phase: "triage"
---

Triage a control/runtime task in OPT before implementation.

Input:

{{input}}

Execution requirements:

1. Map touched modules to module-intent guardrails.
2. Classify risk (critical/high/medium/low) with rationale.
3. Enumerate invariants that must remain unchanged.
4. Produce the smallest safe implementation batch.
5. Route focused tests and logging checks.

Output format:

1. Triage summary.
2. Risk matrix.
3. Invariants checklist.
4. Proposed edit batch.
5. Validation command list.

---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, control, triage]
name: "Control Triage"
description: "Classify control-loop change risk, touched invariants, and focused validation requirements before implementation."
argument-hint: "Task objective, touched control paths, and risk tolerance."
agent: "Control"
campaign: "control"
phase: "triage"
---

Triage a control task in OPT before implementation.

Input:

{{input}}

Execution requirements:

1. Map touched modules to module-intent guardrails.
2. Classify risk (critical/high/medium/low) with rationale.
3. Enumerate invariants that must remain unchanged.
4. Mark any intended behavior changes or regressions explicitly, with directional rationale.
5. Produce the smallest safe implementation batch and route focused tests.

Output format:

1. Triage summary.
2. Risk matrix.
3. Invariants checklist.
4. Proposed edit batch.
5. Validation command list.

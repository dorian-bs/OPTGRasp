---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, ui, shared-state, review]
name: "Review UI Shared-State Change"
description: "Review dashboard/shared-state changes for thread safety, persistence schema safety, and deterministic runtime coupling."
argument-hint: "PR summary or task scope with touched UI/shared-state paths."
agent: "UI Shared-State Specialist"
campaign: "ui-shared-state"
phase: "review"
---

Review a UI/shared-state change for safety and determinism.

Input:

{{input}}

Execution requirements:

1. Check lock-safe shared-state access patterns.
2. Check UI-thread versus worker-thread API boundaries.
3. Check persistence payload/schema compatibility.
4. Route required UI/shared-state regression tests.

Output format:

1. Findings by severity.
2. Risks and blockers.
3. Required fixes.
4. Validation commands.

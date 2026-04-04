---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, ui, shared-state]
name: "Generate UI Shared-State Review"
description: "Review UI and SharedState thread-boundary safety and persistence contracts, then generate a dated report under docs/reference/30_reviews/ui-shared-state."
argument-hint: "UI/runtime surfaces to inspect, concurrency concerns, and persistence payload areas of interest."
agent: "UI Shared-State Specialist"
campaign: "periodic-reviews"
phase: "ui-shared-state"
---

Generate a UI shared-state review for OPT.

Input:

{{input}}

Execution requirements:

1. Audit lock-safe SharedState access, UI-thread and physics-thread boundaries, and persistence schema safety.
2. Inspect dashboard callbacks and runtime update paths for race and silent failure risks.
3. Run the minimum UI/shared-state validation bundle and report exact outcomes.
4. Produce a new report file at:
   - `docs/reference/30_reviews/ui-shared-state/ui-shared-state-review-YYYY-MM-DD.md`

Output format:

1. Scope and invariants.
2. Findings by severity.
3. Concurrency and persistence risk matrix.
4. Remediation recommendations.
5. Validation outcomes.

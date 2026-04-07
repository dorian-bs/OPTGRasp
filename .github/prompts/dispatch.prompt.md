---
type: prompt
status: active
updated: 2026-04-07
version: 1.1
tags: [prompt, governance, routing, dispatch]
name: "Dispatch Agent"
description: "Route a task to the best AOPT-stack agent and emit focused validation commands based on touched paths and risk signals."
---

Route an OPT development task to the best specialist agent and produce the exact test route.

Input:

{{input}}

Execution requirements:

1. Extract explicit file paths from input when available.
2. If paths are missing, infer likely subsystem from keywords and known module names.
3. Score each specialist agent using path-prefix and keyword evidence:
   - `Control`
   - `Runtime`
   - `Sensor`
   - `UI`
   - `Optimization`
   - `AOPT`
4. Choose one primary agent. If scope spans multiple high-risk surfaces, emit an ordered split plan with secondary specialists.
5. Emit focused validation commands from `CLAUDE.md > Test Commands (Canonical Source)` for the detected surfaces. Map domains as follows:
   - Control → Control/runtime commands
   - Runtime → Control/runtime commands
   - UI/shared-state → UI/SharedState commands
   - Sensor/modeling → Sensor commands
   - Optimization/validation → Optimization commands
   - Governance/indexing → Governance commands
6. Surface realism/determinism blockers when task intent appears to weaken bounded outputs, fallback clarity, or thread safety.

Output format:

1. Primary agent recommendation.
2. Confidence score (0.00-1.00) and evidence.
3. Optional split execution order for secondary specialists.
4. Focused validation commands.
5. Risk blockers and assumptions.

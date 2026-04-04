---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, control, runtime, safety]
name: "Generate Control Runtime Safety Review"
description: "Review control-loop and physics-runtime safety invariants, then generate a dated report under docs/reference/30_reviews/control-runtime-safety."
argument-hint: "Touched runtime/control modules, known incidents, and desired strictness for invariant checks."
agent: "Control Runtime Safety Specialist"
campaign: "periodic-reviews"
phase: "control-runtime-safety"
---

Generate a control runtime safety review for OPT.

Input:

{{input}}

Execution requirements:

1. Audit bounded-output guarantees, fallback semantics, controller cadence, reset determinism, and scenario synchronization.
2. Identify silent-failure paths and observability gaps in runtime-critical branches.
3. Run the minimum control/runtime safety test bundle and report exact outcomes.
4. Produce a new report file at:
   - `docs/reference/30_reviews/control-runtime-safety/control-runtime-safety-review-YYYY-MM-DD.md`

Output format:

1. Invariants audited.
2. Findings by severity.
3. Determinism and safety risk matrix.
4. Focused remediation plan.
5. Validation results and acceptance criteria.

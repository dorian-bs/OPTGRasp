---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, optimization, validation]
name: "Generate Optimization Validation Review"
description: "Review optimization reproducibility, sampling behavior, objective integrity, and artifact contracts, then generate a dated report under docs/reference/30_reviews/optimization-validation."
argument-hint: "Optimization mode, scenario set, reproducibility constraints, and artifact/reporting requirements."
agent: "Optimization Validation Specialist"
campaign: "periodic-reviews"
phase: "optimization-validation"
---

Generate an optimization validation review for OPT.

Input:

{{input}}

Execution requirements:

1. Audit optimization preference schema use, scenario sampling determinism, and result artifact integrity.
2. Evaluate objective decomposition and normalization risks.
3. Run optimization-focused validation suites and report exact outcomes.
4. Produce a new report file at:
   - `docs/reference/30_reviews/optimization-validation/optimization-validation-review-YYYY-MM-DD.md`

Output format:

1. Scope and methodology.
2. Findings by severity.
3. Reproducibility and schema risk matrix.
4. Recommended improvements.
5. Validation outcomes and follow-up actions.

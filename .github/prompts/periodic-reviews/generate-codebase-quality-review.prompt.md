---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, codebase-quality]
name: "Generate Codebase Quality Review"
description: "Run a comprehensive quality review and generate a dated report under docs/reference/30_reviews/codebase-quality."
argument-hint: "Review date, focus modules, and validation depth (quick/standard/deep)."
agent: "OPT Development Generalist"
campaign: "periodic-reviews"
phase: "codebase-quality"
---

Generate a dated codebase quality review for OPT.

Input:

{{input}}

Execution requirements:

1. Read intended-use docs: architecture, control modeling, sensor modeling, optimization and validation, collaboration playbook.
2. Run focused plus broad validation when feasible and report actual command outcomes.
3. Summarize what is correct, what regressed, and what can be improved with severity-ranked findings.
4. Produce a new report file at:
   - `docs/reference/30_reviews/codebase-quality/codebase-quality-review-YYYY-MM-DD.md`
5. Update index surfaces if needed:
   - `docs/reference/30_reviews/codebase-quality/codebase-quality-reviews.md`
   - `docs/reference/30_reviews/reviews-index.md`

Output format:

1. Executive summary.
2. Evidence baseline.
3. Strengths.
4. Findings by severity.
5. Prioritized roadmap (P0, P1, P2).
6. Validation results and residual risks.

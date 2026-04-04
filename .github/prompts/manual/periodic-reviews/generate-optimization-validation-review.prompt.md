---
type: prompt
status: active
updated: 2026-04-04
version: 1.1
tags: [prompt, reviews, periodic, optimization, validation]
name: "Generate Optimization Validation Review"
description: "Review optimization reproducibility, sampling behavior, objective integrity, and artifact contracts, then generate a dated report under docs/reference/30_reviews/optimization-validation."
argument-hint: "Optimization mode, scenario set, reproducibility constraints, and artifact/reporting requirements."
agent: "Optimization"
campaign: "periodic-reviews"
phase: "optimization-validation"
---

Generate an optimization validation review for OPT.

Input:

{{input}}

Execution requirements:

1. Audit optimization preference schema use, scenario sampling determinism, and result artifact integrity.
2. Evaluate objective decomposition and normalization risks.
3. Verify parallel optimization runtime-metric integrity when available: `runtime_metrics.schema_version`, `worker_error_ratio`, `candidate_eval_wall_s_mean`, and per-generation runtime metrics.
4. Include one empirical artifact from `run/architecture/profile_parallel_optimization.py` when parallel workers are in scope.
5. Run optimization-focused validation suites and report exact outcomes.
6. Produce a new report file at:
   - `docs/reference/30_reviews/optimization-validation/optimization-validation-review-YYYY-MM-DD.md`

Output format:

1. Scope and methodology.
2. Findings by severity.
3. Reproducibility and schema risk matrix.
4. Parallel runtime metric audit.
5. Recommended improvements.
6. Validation outcomes and follow-up actions.

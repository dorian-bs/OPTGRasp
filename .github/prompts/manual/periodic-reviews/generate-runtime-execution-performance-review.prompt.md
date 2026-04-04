---
type: prompt
status: active
updated: 2026-04-04
version: 1.1
tags: [prompt, reviews, periodic, runtime, performance]
name: "Generate Runtime Execution Performance Review"
description: "Profile runtime throughput and stage costs, then generate a dated report under docs/reference/30_reviews/runtime-execution-performance."
argument-hint: "Controller type, controller rate, fidelity profile, speed scales, and comparison baseline artifact."
agent: "Optimization"
campaign: "periodic-reviews"
phase: "runtime-execution-performance"
---

Generate a runtime execution performance review for OPT.

Input:

{{input}}

Execution requirements:

1. Run reproducible profiling for runtime pipeline and, when relevant, UI-coupling variants.
2. When optimization throughput is in scope, run `run/architecture/profile_parallel_optimization.py` and include its JSON artifact in the evidence set.
3. Compare against explicit baseline artifacts and quantify deltas.
4. Highlight bottlenecks by stage share, fidelity profile, and parallel-orchestration metrics.
5. Explicitly report these optimization runtime metrics when available: `candidate_eval_wall_s_mean`, `candidate_wall_per_sim_s_mean`, `parallel_submit_overhead_pct_of_run`, `parallel_future_wait_share_pct_of_run`, `worker_error_ratio`.
6. Preserve safety contracts: do not recommend speed gains that reduce control realism or deterministic behavior.
7. Produce a new report file at:
   - `docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-review-YYYY-MM-DD.md`

Output format:

1. Scope and methodology.
2. Artifact list and commands.
3. Throughput and latency deltas.
4. Parallel orchestration cost breakdown.
5. Bottleneck analysis.
6. Recommended optimizations with risk classification.
7. Validation and next-iteration plan.

---
type: prompt
status: active
updated: 2026-04-04
version: 1.1
tags: [prompt, reviews, periodic, planning]
name: "Plan Periodic Review Cycle"
description: "Build a recurring OPT review schedule, scope matrix, and evidence checklist aligned with realism, determinism, and runtime safety goals."
argument-hint: "Cadence target, team bandwidth, mandatory review domains, and desired report depth."
agent: "AOPT"
campaign: "periodic-reviews"
phase: "plan-cycle"
---

Plan a recurring review cycle for OPT.

Input:

{{input}}

Execution requirements:

1. Build a review calendar with weekly, biweekly, and monthly options.
2. Map each review domain (architecture, codebase quality, runtime execution performance, control runtime safety, UI shared-state, sensor realism, optimization validation) to owners, specialist agents, evidence sources, and required validation commands.
3. Include report file naming and storage rules under `docs/reference/30_reviews/<domain>/`, including architecture deep-dive naming conventions.
4. Include optimization-performance evidence requirements for parallel runs, including `run/architecture/profile_parallel_optimization.py` artifacts and runtime-metric integrity checks (`worker_error_ratio`, `candidate_eval_wall_s_mean`, `parallel_future_wait_share_pct_of_run`).
5. Include escalation triggers for realism, determinism, and runtime-safety regressions.
6. Provide a minimal execution checklist that can be copied into future sessions.

Output format:

1. Recommended cadence plan.
2. Domain matrix.
3. Per-domain evidence checklist.
4. Validation command matrix.
5. Kickoff prompt sequence for one full review cycle.

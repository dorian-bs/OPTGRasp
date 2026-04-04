---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, runtime, performance]
name: "Generate Runtime Execution Performance Review"
description: "Profile runtime throughput and stage costs, then generate a dated report under docs/reference/30_reviews/runtime-execution-performance."
argument-hint: "Controller type, controller rate, fidelity profile, speed scales, and comparison baseline artifact."
agent: "Optimization Validation Specialist"
campaign: "periodic-reviews"
phase: "runtime-execution-performance"
---

Generate a runtime execution performance review for OPT.

Input:

{{input}}

Execution requirements:

1. Run reproducible profiling for runtime pipeline and, when relevant, UI-coupling variants.
2. Compare against explicit baseline artifacts and quantify deltas.
3. Highlight bottlenecks by stage share and by fidelity profile.
4. Preserve safety contracts: do not recommend speed gains that reduce control realism or deterministic behavior.
5. Produce a new report file at:
   - `docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-review-YYYY-MM-DD.md`

Output format:

1. Scope and methodology.
2. Artifact list and commands.
3. Throughput and latency deltas.
4. Bottleneck analysis.
5. Recommended optimizations with risk classification.
6. Validation and next-iteration plan.

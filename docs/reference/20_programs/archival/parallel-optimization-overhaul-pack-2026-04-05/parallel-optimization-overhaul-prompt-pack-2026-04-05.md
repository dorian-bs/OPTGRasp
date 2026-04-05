---
type: prompt-pack
status: active
updated: 2026-04-05
tags: [llm, workflow, optimization, parallel, prompts]
---

# Parallel Optimization Overhaul Prompt Pack (2026-04-05)

This pack stores standalone prompts for fixing correctness bugs, throughput bottlenecks, and resource lifecycle issues in the OPT parallel optimization pipeline.

Based on the deep audit performed on 2026-04-05 covering batch sizing, future timeouts, worker lifecycle, preview policy, determinism, and memory management.

## Primary Goals

1. Fix correctness bug: partial batch drop when workers do not divide population size.
2. Prevent main-thread deadlocks from worker hangs via future timeouts.
3. Eliminate CPU waste from synchronous preview evaluation blocking the critical path.
4. Add proper worker process lifecycle cleanup to prevent resource leaks.
5. Restore deterministic optimization behavior with seeded RNG.
6. Bound memory growth from global scored accumulation.
7. Validate all changes with focused tests and profiling.

## How To Use

1. Open a separate context window for each batch.
2. Read shared context first: [shared-context.md](./shared-context.md)
3. Read the audit memory: /memories/repo/parallel_optimization_audit_2026_04_05.md
4. Copy one prompt file from this pack.
5. Execute only that prompt objective.
6. Run the validation in that prompt before closing the batch.

## Suggested Execution Order

1. [prompt-1a-batch-sizing-and-worker-restriction-fix.prompt.md](./prompt-1a-batch-sizing-and-worker-restriction-fix.prompt.md) — P0 correctness
2. [prompt-2a-future-timeout-and-worker-health.prompt.md](./prompt-2a-future-timeout-and-worker-health.prompt.md) — P0 reliability
3. [prompt-3a-preview-evaluation-decoupling.prompt.md](./prompt-3a-preview-evaluation-decoupling.prompt.md) — P1 throughput
4. [prompt-4a-worker-lifecycle-and-cleanup.prompt.md](./prompt-4a-worker-lifecycle-and-cleanup.prompt.md) — P1 resource safety
5. [prompt-5a-determinism-and-memory-bounds.prompt.md](./prompt-5a-determinism-and-memory-bounds.prompt.md) — P2 determinism + memory
6. [prompt-6a-validation-profiling-finalization.prompt.md](./prompt-6a-validation-profiling-finalization.prompt.md) — final validation

## Shared Context

Read [shared-context.md](./shared-context.md) before any batch.

## Audit Findings Reference

Full audit findings with severity ratings, exact line references, and reproduction details are stored in:

- /memories/repo/parallel_optimization_audit_2026_04_05.md

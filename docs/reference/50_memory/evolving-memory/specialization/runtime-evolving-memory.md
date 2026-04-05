---
type: memory
memory-class: evolving
specialization: runtime
status: active
updated: 2026-04-05
confidence: medium
promotion-target: ../../fixed-memory/specialization/runtime-fixed-memory.md
tags: [memory, evolving, runtime, determinism]
---

# Runtime Evolving Memory

## Current Process Model

- `PhysicsThread` composes environment bootstrap, sensing, control lifecycle, actuation, stepping, render pacing, and telemetry publication.
- `SharedState` remains the lock-protected handoff surface between UI intent and physics execution.
- Reset and warmup behavior are explicit lifecycle phases rather than background side effects.
- Hook-captured runtime edits land in the [Runtime Work Queue](../../active-memory/operational-queues/runtime-work-queue.md) before consolidation into this note.

## Verified Anchors

- Physics thread never calls DearPyGui APIs; UI thread never steps MuJoCo state.
- SharedState mutations crossing thread boundaries remain lock-protected.

## Active Uncertainties

- Scenario synchronization details when throughput settings or preview policies evolve.
- Sample queue behavior and observability when runtime pacing differs between UI-backed and headless execution.

## Promotion Candidates

- The current reset lifecycle contract is a strong candidate for fixed memory once the latest simplification wave stops moving.
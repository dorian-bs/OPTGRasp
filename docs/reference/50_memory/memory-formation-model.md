---
type: reference
status: active
updated: 2026-04-05
tags: [memory, model, llm, knowledge-system]
---

# Memory Formation Model

OPT's reference vault now uses a brain-inspired memory model.
The goal is not to imitate biology literally, but to give agents a disciplined way to separate short-lived understanding from durable knowledge.

## Layer Mapping

1. Working context
   - Lives in the active task, session notes, and immediate file reads.
   - It is useful for execution but too volatile for canonical reference storage.
2. Active memory
   - Lives in `50_memory/active-memory/`.
   - It captures hook-visible work, legacy repo-memory imports, and consolidation backlogs before curated notes are updated.
3. Evolving memory
   - Lives in `50_memory/evolving-memory/`.
   - It behaves like a provisional learning layer: recent process understanding, unresolved edges, and cross-domain observations live here first.
4. Fixed memory
   - Lives in `50_memory/fixed-memory/`.
   - It behaves like a consolidated semantic and procedural layer: durable rules, storage conventions, and stable system invariants live here.

## Formation Loop

1. Signal capture
   - Gather evidence from module notes, tests, review notes, runtime observations, architectural context, and hook-visible edit events.
2. Active-memory ingestion
   - Record hook-visible work in ledgers, queues, and legacy import catalogs before durable notes are touched.
3. Encoding
   - Write the best current explanation into the appropriate evolving-memory note.
4. Conflict resolution
   - Compare new understanding against existing fixed memory and adjacent domain notes.
5. Consolidation
   - Move the validated invariant into fixed memory once it is stable enough to guide future work.
6. Reconsolidation
   - If a fixed rule stops matching the codebase, move it back into evolving memory and rewrite the fixed rule only after revalidation.

## Evidence Sources

- [App Development Code Map](../60_code-map/app-development-code-map.md)
- `docs/reference/60_code-map/modules/*.md`
- [Reviews Index](../30_reviews/reviews-index.md)
- [Agentic Development Operating System](../40_llm-workflow/agentic-development-operating-system.md)
- [Shared Memory Governance Instruction](../../../.github/instructions/reference-memory-governance.instructions.md)

## Storage Boundaries

- Keep hook-managed capture ledgers, operational queues, and legacy memory imports in `50_memory/active-memory/`.
- Keep dated audits and one-off historical evidence in `30_reviews/`.
- Keep active program plans in `20_programs/`.
- Keep generated structure artifacts in `60_code-map/`.
- Keep executable agentic governance in `.github/`.
- Keep durable cross-task memory in `50_memory/`.
- Keep `/memories/repo` as a legacy external source, not as the canonical in-repo memory layer.

## Promotion Heuristics

Promote into fixed memory when a note is test-backed, repeated across multiple tasks, or clearly defines a contract another agent should follow.

## Demotion Heuristics

Demote into evolving memory when the rule is no longer clearly true, depends on a temporary implementation detail, or lost its validation backing during refactor.
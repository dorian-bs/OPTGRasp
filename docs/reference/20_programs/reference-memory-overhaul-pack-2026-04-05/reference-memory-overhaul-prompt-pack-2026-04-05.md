---
type: prompt-pack
status: active
updated: 2026-04-05
tags: [memory, llm, prompts, maintenance]
---

# Reference Memory Overhaul Prompt Pack (2026-04-05)

This pack is for future maintenance of the new active-memory, evolving-memory, and fixed-memory system.
It exists so later sessions can continue the workflow cleanly even though the platform does not support automatic conversation compaction and chained fresh sessions from inside one agent turn.

## Prompt 1: Active-Memory Audit

Review `docs/reference/50_memory/active-memory/` plus `run/architecture/reference_memory_pipeline.py` and verify that hook-captured ledgers and queues still match the intended routing rules.
Focus on deterministic output, queue usefulness, and whether active-memory is staying operational rather than becoming another long-term note dump.

## Prompt 2: Legacy Import Refresh

Audit the current `/memories/repo` corpus and refresh `docs/reference/50_memory/active-memory/state/legacy-repo-memory-manifest.json`.
Make sure every legacy note still has the right primary migration target and canonical destination, then rerender the generated import catalog.

## Prompt 3: Promotion Review

Read `docs/reference/50_memory/active-memory/consolidation/pending-promotions.md`, the relevant operational queue, and the destination evolving or fixed memory notes.
Promote only validation-backed, repeated, or clearly contract-bearing knowledge.
If a rule is still provisional, keep it in evolving memory and leave fixed memory unchanged.

## Prompt 4: Queue Pruning And Review Archival

Inspect the generated operational queues and monthly capture ledger.
Move historically significant work into `docs/reference/30_reviews/` or an appropriate program note, then leave the queue focused on unresolved consolidation work.
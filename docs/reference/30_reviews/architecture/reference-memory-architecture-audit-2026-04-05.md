---
type: review
status: active
updated: 2026-04-05
tags: [architecture, memory, llm, hooks, audit]
---

# Reference Memory Architecture Audit (2026-04-05)

## Summary

The current reference-memory system has the right durable knowledge split, but it was missing an operational ingestion layer.
Fixed memory and evolving memory were both canonical, while `/memories/repo` had become the de facto history and handoff store outside the repo's maintainable documentation architecture.

## Findings

1. The vault had no active capture plane.
   - `docs/reference/50_memory/` separated evolving and fixed memory correctly.
   - There was no canonical place for hook-visible LLM work before consolidation.
2. `/memories/repo` had accumulated the historical knowledge corpus.
   - That material was useful but external to the workspace and not governed by vault structure rules.
   - It could not serve as the primary long-term architecture because repository code cannot move or prune it directly.
3. Existing hooks enforced structure, not memory formation.
   - Markdown governance, asset integrity, and Python documentation gates were all defensive quality checks.
   - None of them projected accepted work into the memory system.
4. Auto-promotion into fixed memory would be unsafe.
   - Hook payloads do not provide enough context to determine durable truth.
   - Validation-backed human consolidation remains necessary.

## Directional Change

The new design intentionally adds a third layer under `docs/reference/50_memory/`:

1. `active-memory/`
   - hook-managed capture ledgers
   - operational queues
   - consolidation backlogs
   - legacy repo-memory import catalogs
2. `evolving-memory/`
   - curated provisional understanding
3. `fixed-memory/`
   - stable guidance and invariants

This is an intentional behavior change.
The vault no longer assumes that evolving memory is the first capture point for all work.
Instead, evolving memory becomes the reviewed output of active capture plus human or agent consolidation.

## Constraints

1. The active hook path can only observe hook payloads plus repository state.
2. The external `/memories/repo` backend cannot be physically migrated by repository code.
3. Generated active-memory notes must stay deterministic and low-noise.
4. Fixed memory must remain manually curated and validation-backed.

## Migration Decision

The legacy repo-memory corpus is imported through a manifest-backed catalog in `docs/reference/50_memory/active-memory/legacy-repo-memory/`.
That catalog groups every legacy note into one primary migration target:

1. fixed-memory candidate
2. evolving-memory candidate
3. dated-review evidence
4. program-handoff artifact
5. reference material
6. archive-only material
7. machine-ledger material

## Acceptance Criteria

1. Active-memory capture runs automatically from the post-tool hook chain.
2. The vault exposes generated ledgers, queues, and legacy import catalogs.
3. Memory governance describes the three-layer model explicitly.
4. Legacy repo-memory is represented inside the reference vault without pretending the external store can be rewritten.
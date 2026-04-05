---
type: program
status: active
updated: 2026-04-05
tags: [memory, llm, hooks, migration, program]
---

# Reference Memory Overhaul Program (2026-04-05)

## Objective

Generalize OPT's memory system so LLM-visible work is captured automatically, routed into a maintainable active-memory layer, and then reviewed into evolving memory and fixed memory through explicit governance.

## Program Decision

Keep the existing fixed-memory and evolving-memory layers.
Add an active-memory layer as the operational capture and migration plane instead of overloading evolving memory with raw hook events.

## Deliverables

1. Hook-driven capture path
   - `.github/hooks/scripts/post_tool_reference_memory_capture.py`
   - `run/architecture/reference_memory_pipeline.py`
2. Canonical active-memory folder architecture
   - capture ledgers
   - operational queues
   - consolidation backlog notes
   - legacy repo-memory catalog
3. Legacy repo-memory manifest and generated import views
4. Governance and vault updates
5. Focused regression coverage for the new hook path

## Execution Stages

1. Stage 1: Audit and architecture definition
   - Completed in `docs/reference/30_reviews/architecture/reference-memory-architecture-audit-2026-04-05.md`
2. Stage 2: Active-memory implementation
   - Add the pipeline CLI and post-tool capture hook.
   - Generate active-memory views from state and manifest.
3. Stage 3: Legacy migration import
   - Represent the external `/memories/repo` corpus through a manifest-backed catalog.
   - Do not attempt to rewrite or delete the external memory store from repository code.
4. Stage 4: Governance sync
   - Update memory governance, vault structure, workflow mirrors, and hook registry surfaces.
5. Stage 5: Validation and regeneration
   - Run focused hook and governance tests.
   - Regenerate the code map because a new tooling entrypoint was introduced.

## Success Criteria

1. Active-memory becomes the first-class ingest plane for hook-visible work.
2. Evolving memory and fixed memory remain curated rather than auto-written.
3. Legacy repo-memory is visible from the vault in a maintainable structure.
4. Hook automation remains fail-open and does not destabilize the editing loop.

## Residual Risks

1. Hook payloads still do not expose full test-output context.
2. Multi-domain work items require human review before promotion.
3. The legacy repo-memory store remains external and must be treated as source evidence.
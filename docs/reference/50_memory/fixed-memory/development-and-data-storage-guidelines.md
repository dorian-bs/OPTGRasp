---
type: memory
memory-class: fixed
specialization: cross-cutting
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: AGENTS.md,.github/copilot-instructions.md,docs/reference/00_home/VAULT-STRUCTURE.md
tags: [memory, fixed, guidelines, storage]
---

# Development And Data Storage Guidelines

## Canonical Guidance

- Use `active-memory/` as the first capture plane for hook-visible work, not fixed memory or evolving memory.
- Keep one durable concept per note and link instead of copying the same explanation into multiple places.
- Put provisional understanding in evolving memory first; fixed memory should only hold consolidated knowledge.
- When a stable rule changes, update the fixed note and the affected evolving note in the same change so the system keeps its learning trail.
- Keep intentional behavior changes explicit; fixed memory should describe the new contract, not hide the delta.
- Treat `/memories/repo` as a legacy source catalogued under active memory rather than as the canonical user-facing memory system.

## Canonical Data-Storage Rules

- `docs/reference/50_memory/active-memory/` stores hook-managed capture, consolidation queues, and legacy repo-memory imports.
- `docs/reference/50_memory/evolving-memory/` stores provisional understanding and process learning.
- `docs/reference/50_memory/fixed-memory/` stores stable guidance and domain invariants.
- `docs/reference/30_reviews/` stores dated audits, evidence, and historical comparisons.
- `docs/reference/20_programs/` stores active plans and execution programs.
- `docs/reference/60_code-map/` stores generated structure and intent maps only.
- `.github/` stores executable agentic governance and instruction surfaces.
- `data/` stores runtime artifacts, plots, validation outputs, and sensor-model data.
- `/memories/repo` is a legacy external source. Import it through the active-memory manifest instead of extending it as the canonical user-facing memory layer.

## Update Triggers

- a new durable development rule emerges
- a data-storage convention changes
- a cross-domain invariant becomes stable enough to enforce
- a previously fixed rule is invalidated and must be rewritten

## Validation Backing

- `AGENTS.md`
- `.github/copilot-instructions.md`
- [Reference Vault Structure Contract](../../00_home/VAULT-STRUCTURE.md)
- [Agentic Development Operating System](../../40_llm-workflow/agentic-development-operating-system.md)
- [Shared Memory Governance Instruction](../../../../.github/instructions/reference-memory-governance.instructions.md)

## Data And Storage Implications

- Do not auto-promote hook-captured work directly into fixed memory.
- Do not mix generated artifacts, dated reviews, and stable memory in the same note.
- Do not use fixed memory as a substitute for registry updates or changelog updates.
- Prefer promoting stable ideas out of evolving memory rather than keeping two competing sources of truth.
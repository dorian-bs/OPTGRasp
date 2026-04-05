---
type: instruction
status: active
updated: 2026-04-05
version: 1.0
tags: [instruction, memory, reference-vault, agentic]
description: "Use when editing the reference-memory system so all agents store evolving and fixed knowledge consistently."
name: "Reference Memory Governance Convention"
applyTo: "docs/reference/50_memory/**/*.md"
---

# Reference Memory Governance Convention

Apply this convention for all notes under `docs/reference/50_memory/`.

## Goals

- Keep OPT's reference vault operating like a brain-inspired memory system with clear active, provisional, and consolidated layers.
- Give every specialist agent one shared update contract while preserving domain ownership.
- Prevent drift between current process understanding, fixed guidance, and data-storage rules.

## Memory Model

1. Active memory (`docs/reference/50_memory/active-memory/`)
   - Hook-managed operational layer for capture, queues, consolidation backlogs, and legacy repo-memory imports.
   - Can be generated or machine-written as long as outputs remain deterministic and compact.
   - Must never be treated as durable guidance without explicit review.
2. Evolving memory (`docs/reference/50_memory/evolving-memory/`)
   - Hippocampus-like layer for provisional understanding.
   - Stores current process models, active uncertainties, and promotion candidates.
   - Can change quickly when architecture understanding improves.
3. Fixed memory (`docs/reference/50_memory/fixed-memory/`)
   - Cortex-like layer for consolidated knowledge.
   - Stores stable development rules, data-storage guidance, and validated invariants.
   - Changes only when the underlying contract intentionally changes.
3. Cross-cutting versus specialization memory
   - Cross-cutting notes explain whole-system flows and shared update rules.
   - Specialization notes hold domain-local memory for `AOPT`, `Control`, `Runtime`, `Sensor`, `UI`, and `Optimization`.
   - Any agent may update an adjacent domain note when a change crosses boundaries, but it must leave the ownership trail explicit.

## Required Update Loop

1. Capture
   - Record hook-visible work and legacy imports in active memory first.
2. Encode
   - Capture new process understanding in evolving memory after non-trivial work.
3. Link
   - Link to code-map notes, review notes, tests, and canonical docs instead of duplicating large explanations.
4. Consolidate
   - Promote an evolving insight into fixed memory only when it is repeated, validated, or clearly contract-bearing.
5. Reconcile
   - If a fixed memory becomes uncertain, demote it back into evolving memory with an explicit reason.
6. Refresh
   - Update metadata, prune stale hypotheses, and keep each note compact enough to remain high-signal.

## Metadata Contract

Every memory note should keep these frontmatter keys explicit:

- `type`
- `memory-class`
- `specialization`
- `status`
- `updated`
- `tags`

Recommended keys:

- active memory: `generated-by`, `source-manifest`, `capture-window`
- evolving memory: `confidence`, `promotion-target`, `review-trigger`
- fixed memory: `stability`, `backing-evidence`

## Section Contract

Use these canonical sections where they add signal.

For active memory:

- `Capture Scope`
- `Pending Consolidation`
- `Legacy Import Summary`

For evolving memory:

- `Current Process Model`
- `Verified Anchors` or `Observed Stable Patterns`
- `Active Uncertainties`
- `Promotion Candidates`

For fixed memory:

- `Canonical Guidance`
- `Update Triggers`
- `Validation Backing`
- `Data And Storage Implications`

## Ownership Rules

- `AOPT` owns the cross-cutting memory index, promotion rules, and contradictions between domains.
- `Control` owns force-loop, controller, and actuation-memory notes.
- `Runtime` owns loop cadence, reset, and runtime-thread memory notes.
- `Sensor` owns sensor realism, calibration, and fallback memory notes.
- `UI` owns dashboard, shared-state, and persistence memory notes.
- `Optimization` owns search, reproducibility, and result-schema memory notes.
- Any specialist may edit another specialization note when necessary, but must also update the affected evolving note or fixed note in its own domain if the change is truly cross-cutting.

## Promotion Rules

Promote evolving memory into fixed memory only when at least one of these is true:

- The understanding is backed by active tests or canonical docs.
- The same pattern has held across multiple changes or reviews.
- The note now describes a durable invariant rather than a local observation.

Do not promote when the content is still hypothesis-driven, branch-specific, or likely to move during the next refactor wave.

## Demotion Rules

Demote fixed memory back into evolving memory when any of these are true:

- A refactor or review contradicts the old rule.
- The prior guidance depended on a now-removed architecture path.
- Validation coverage is missing for a rule that used to be stable.

## Anti-Patterns

- Auto-promoting hook-captured work directly into fixed memory.
- Dumping full task logs into memory notes.
- Copying review conclusions verbatim into multiple notes.
- Treating a one-off observation as fixed guidance.
- Leaving contradictions unresolved across specialization notes.
- Using fixed memory as a changelog.

## Structural Sync Requirements

When memory structure changes, update these surfaces in the same change:

1. `docs/reference/50_memory/memory-system-index.md`
2. `docs/reference/50_memory/active-memory/active-memory-index.md`
3. `docs/reference/00_home/opt-local-brain-home.md`
4. `docs/reference/00_home/VAULT-STRUCTURE.md`
5. relevant agent files in `.github/agents/` if startup context or ownership changes
6. `.github/agentic-assets-registry.md`, `.github/hooks/hook-surface.md`, `.github/instructions/instruction-registry.md`, `.github/instructions/instruction-surface.md`, and the mirrored workflow registry if this instruction surface changes

## Validation

Run governance coverage after changing `.github` instruction surfaces:

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
```
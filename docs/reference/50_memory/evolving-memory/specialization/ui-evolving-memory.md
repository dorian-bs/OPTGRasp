---
type: memory
memory-class: evolving
specialization: ui
status: active
updated: 2026-04-05
confidence: medium
promotion-target: ../../fixed-memory/specialization/ui-fixed-memory.md
tags: [memory, evolving, ui, shared-state]
---

# UI Evolving Memory

## Current Process Model

- Dashboard callbacks normalize values, write through shared state, and trigger explicit side effects such as resets or persistence refreshes.
- Plot surfaces remain consumers of runtime-published data rather than independent producers.
- Persistence stays safe only when UI field names, normalization, and shared-state schema evolve together.
- Hook-captured UI edits land in the [UI Work Queue](../../active-memory/operational-queues/ui-work-queue.md) before consolidation into this note.

## Verified Anchors

- Dashboard callbacks follow the `_set_var` → `_normalize_callback_value` → lock-protected state write → `_apply_var_side_effects` path.
- Plot surfaces remain consumers of runtime-published data rather than independent producers.

## Active Uncertainties

- Optimization-tab growth and how much state it should own directly versus derive from shared defaults.
- Boundaries between UI-only convenience state and canonical persisted state.

## Promotion Candidates

- Dynamic plot naming and callback-side-effect rules are close to fixed memory if the current control-surface rework remains stable.
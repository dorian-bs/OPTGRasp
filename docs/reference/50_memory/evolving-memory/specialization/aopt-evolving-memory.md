---
type: memory
memory-class: evolving
specialization: aopt
status: active
updated: 2026-04-05
confidence: medium
promotion-target: ../../fixed-memory/specialization/aopt-fixed-memory.md
tags: [memory, evolving, aopt, orchestration]
---

# AOPT Evolving Memory

## Current Process Model

- `AOPT` resolves repository rules, code-map context, shared memory context, and touched collaborators before editing.
- It delegates to a specialist when the change is concentrated in a high-risk subsystem, otherwise it keeps the work end-to-end.
- Structural changes in `.github` or `docs/reference` require simultaneous registry and mirror updates.
- Hook-visible work now lands in generated active-memory ledgers and queues before any curated memory note is rewritten.

## Verified Anchors

- The three-layer memory model (active → evolving → fixed) is structurally wired end-to-end and backed by hook, pipeline, and governance infrastructure.
- Agent startup context loading order is stable: operating contract → code-map → workflow docs → documentation convention → repo decisions → reference-memory context including active-memory.

## Active Uncertainties

- How aggressively short machine-oriented repository memories should be promoted into the reference vault.
- Where cross-domain work should stop using a single evolving note and split into multiple smaller ones.
- How much metadata active-memory items need before the queue becomes more noise than signal.

## Promotion Candidates

- The shared startup sequence for all agents is close to fixed memory, but should be kept provisional until one more structural update uses it end-to-end.
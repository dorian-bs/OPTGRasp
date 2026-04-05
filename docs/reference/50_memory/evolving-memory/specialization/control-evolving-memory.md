---
type: memory
memory-class: evolving
specialization: control
status: active
updated: 2026-04-05
confidence: medium
promotion-target: ../../fixed-memory/specialization/control-fixed-memory.md
tags: [memory, evolving, control, force-loop]
---

# Control Evolving Memory

## Current Process Model

- Sensor force estimates feed a shared intent layer before controller-specific tracking logic takes over.
- `ForceIntentPolicy`, `PIDController`, and `RobustGraspMPC` only stay coherent when runtime cadence and topology mapping remain aligned.
- Live controller parameters are pushed from UI/shared state into the runtime controller lifecycle before actuation routing happens.
- Hook-captured control edits land in the [Control Work Queue](../../active-memory/operational-queues/control-work-queue.md) before consolidation into this note.

## Verified Anchors

- Force-intent phase semantics (PRECONTACT, TRACK, RELEASE) are shared across PID and MPC and backed by focused regression tests.
- Controller output bounds remain explicit in every phase and fallback branch.

## Active Uncertainties

- Controller sampling-rate semantics across defaults, runtime scheduling, and optimization search bounds.
- Release and pre-contact behavior alignment when low-force or near-zero targets are retuned.

## Promotion Candidates

- The rule that shared force-intent semantics must stay aligned across PID and MPC is nearly fixed, but should continue to be backed by focused tests.
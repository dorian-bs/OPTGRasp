---
type: memory
memory-class: evolving
specialization: sensor
status: active
updated: 2026-04-05
confidence: medium
promotion-target: ../../fixed-memory/specialization/sensor-fixed-memory.md
tags: [memory, evolving, sensor, realism]
---

# Sensor Evolving Memory

## Current Process Model

- Sensor configuration resolves through `build_sensor_processor`, which canonicalizes family selection, overrides, and default context.
- `PinchTask` provides contact and geometry context, while runtime sensor handling applies noise, saturation, and force inference behavior.
- The best realism path still prioritizes empirical behavior over idealized shortcuts.
- Hook-captured sensor edits land in the [Sensor Work Queue](../../active-memory/operational-queues/sensor-work-queue.md) before consolidation into this note.

## Verified Anchors

- Sensor family canonicalization through `build_sensor_processor` is deterministic, explicit, and test-covered.
- Fallback-to-ideal behavior stays observable and never silently degrades modeled output.

## Active Uncertainties

- Exact boundaries for strict-mode fallback versus explicit failure.
- Noise and saturation behavior under accelerated runtime or fidelity-profile changes.

## Promotion Candidates

- The rule that fallback-to-ideal behavior must stay explicit and observable already behaves like fixed memory and may be promoted after another confirmed cycle.
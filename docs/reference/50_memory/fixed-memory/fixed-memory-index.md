---
type: moc
memory-class: fixed
specialization: cross-cutting
status: active
updated: 2026-04-05
stability: consolidated
tags: [memory, fixed, guidelines, governance]
---

# Fixed Memory Index

Fixed memory holds OPT's consolidated knowledge.
These notes should be stable enough to guide future work and small enough to stay readable during startup context loading.

This is the third layer of the [three-layer memory model](../memory-system-index.md): active-memory captures hook-visible work, evolving-memory holds provisional understanding, and fixed-memory stores validated durable guidance.

## Cross-Cutting Guidance

- [Development And Data Storage Guidelines](./development-and-data-storage-guidelines.md)

## Specialization Guidance

- [AOPT Fixed Memory](./specialization/aopt-fixed-memory.md)
- [Control Fixed Memory](./specialization/control-fixed-memory.md)
- [Runtime Fixed Memory](./specialization/runtime-fixed-memory.md)
- [Sensor Fixed Memory](./specialization/sensor-fixed-memory.md)
- [UI Fixed Memory](./specialization/ui-fixed-memory.md)
- [Optimization Fixed Memory](./specialization/optimization-fixed-memory.md)

## Use This Layer For

- stable development rules
- durable data-storage guidance
- domain invariants that should survive task-to-task changes
- explicit validation expectations for future edits

## Do Not Use This Layer For

- hook-captured work that has not been reviewed yet
- one-off observations
- incomplete hypotheses
- historical review narratives that belong in dated review notes
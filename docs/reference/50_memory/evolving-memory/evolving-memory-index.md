---
type: moc
memory-class: evolving
specialization: cross-cutting
status: active
updated: 2026-04-05
tags: [memory, evolving, process, llm]
---

# Evolving Memory Index

Evolving memory holds OPT's best current understanding of how the system behaves.
It receives reviewed input from the active-memory layer rather than raw hook capture directly.
These notes are allowed to move quickly, but they should stay evidence-linked and compact.

## Cross-Cutting Note

- [Cross-Cutting Process Understanding](./cross-cutting-process-understanding.md)

## Specialization Notes

- [AOPT Evolving Memory](./specialization/aopt-evolving-memory.md)
- [Control Evolving Memory](./specialization/control-evolving-memory.md)
- [Runtime Evolving Memory](./specialization/runtime-evolving-memory.md)
- [Sensor Evolving Memory](./specialization/sensor-evolving-memory.md)
- [UI Evolving Memory](./specialization/ui-evolving-memory.md)
- [Optimization Evolving Memory](./specialization/optimization-evolving-memory.md)

## Use This Layer For

- current process models
- recent architecture understanding
- unresolved but important edge cases
- candidate rules that may later become fixed guidance

## Do Not Use This Layer For

- raw hook capture that still belongs in active memory
- raw session logs
- duplicate changelog entries
- final invariants that already belong in fixed memory
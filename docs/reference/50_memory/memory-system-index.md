---
type: moc
status: active
updated: 2026-04-05
tags: [memory, llm, knowledge-system, governance]
---

# Reference Memory System

This folder is OPT's canonical brain-like memory layer inside the reference vault.
It separates fast-moving understanding from stable guidance so specialist agents can learn, consolidate, and revise without mixing hypotheses with contracts.

## Start Here

- [Memory Formation Model](./memory-formation-model.md)
- [Evolving Memory Index](./evolving-memory/evolving-memory-index.md)
- [Fixed Memory Index](./fixed-memory/fixed-memory-index.md)
- [Shared Memory Governance Instruction](../../../.github/instructions/reference-memory-governance.instructions.md)

## Memory Layers

1. `evolving-memory/`
   - Provisional process understanding.
   - Holds the best current explanation of how systems behave and where uncertainty still exists.
2. `fixed-memory/`
   - Consolidated guidance and invariants.
   - Holds development rules, data-storage rules, and stable domain contracts.

## Consolidation Path

1. Observe a process or recurring issue.
2. Write the current understanding into evolving memory.
3. Validate it through code, tests, reviews, or repeated successful changes.
4. Promote the durable part into fixed memory.
5. Demote any fixed rule that becomes uncertain back into evolving memory.

## Core Cross-Cutting Notes

- [Cross-Cutting Process Understanding](./evolving-memory/cross-cutting-process-understanding.md)
- [Development And Data Storage Guidelines](./fixed-memory/development-and-data-storage-guidelines.md)

## Specialization Map

| Domain | Evolving Memory | Fixed Memory |
|---|---|---|
| AOPT | [AOPT Evolving Memory](./evolving-memory/specialization/aopt-evolving-memory.md) | [AOPT Fixed Memory](./fixed-memory/specialization/aopt-fixed-memory.md) |
| Control | [Control Evolving Memory](./evolving-memory/specialization/control-evolving-memory.md) | [Control Fixed Memory](./fixed-memory/specialization/control-fixed-memory.md) |
| Runtime | [Runtime Evolving Memory](./evolving-memory/specialization/runtime-evolving-memory.md) | [Runtime Fixed Memory](./fixed-memory/specialization/runtime-fixed-memory.md) |
| Sensor | [Sensor Evolving Memory](./evolving-memory/specialization/sensor-evolving-memory.md) | [Sensor Fixed Memory](./fixed-memory/specialization/sensor-fixed-memory.md) |
| UI | [UI Evolving Memory](./evolving-memory/specialization/ui-evolving-memory.md) | [UI Fixed Memory](./fixed-memory/specialization/ui-fixed-memory.md) |
| Optimization | [Optimization Evolving Memory](./evolving-memory/specialization/optimization-evolving-memory.md) | [Optimization Fixed Memory](./fixed-memory/specialization/optimization-fixed-memory.md) |

## Operating Rules

- Read the fixed note for the touched domain before rewriting its behavior or docs contract.
- Update evolving memory whenever the understanding changes faster than the contract.
- Prefer promotion over duplication: move stable ideas from evolving memory into fixed memory instead of restating them everywhere.
- Cross-domain changes should leave evidence in both the source domain and the affected domain.
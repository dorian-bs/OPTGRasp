---
type: moc
memory-class: active
specialization: cross-cutting
status: active
updated: 2026-04-05
tags: [memory, active, capture, governance, generated]
generated-by: run/architecture/reference_memory_pipeline.py
---

# Active Memory Index

This layer captures hook-visible LLM work, tracks pending consolidation, and catalogs legacy repo-memory sources without promoting them directly into evolving or fixed memory.

## Start Here

- [Capture Routing Contract](./capture-routing-contract.md)
- [Current Capture Ledger](./capture-ledgers/2026-04-capture-ledger.md)
- [Pending Promotions](./consolidation/pending-promotions.md)
- [Demotion Backlog](./consolidation/demotion-backlog.md)
- [Legacy Repo Memory Index](./legacy-repo-memory/legacy-repo-memory-index.md)

## Latest Stats

- Hook-captured work items: 0
- Legacy repo-memory entries cataloged: 69
- Fixed-memory promotion candidates from legacy import: 16

## Operational Queues

- [AOPT Work Queue](./operational-queues/aopt-work-queue.md)
- [Control Work Queue](./operational-queues/control-work-queue.md)
- [Runtime Work Queue](./operational-queues/runtime-work-queue.md)
- [Sensor Work Queue](./operational-queues/sensor-work-queue.md)
- [UI Work Queue](./operational-queues/ui-work-queue.md)
- [Optimization Work Queue](./operational-queues/optimization-work-queue.md)

## Operating Rule

Hook capture is an ingestion layer only. Promote insights into evolving memory and fixed memory through explicit review, validation, and consolidation.

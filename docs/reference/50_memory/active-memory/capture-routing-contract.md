---
type: contract
memory-class: active
specialization: cross-cutting
status: active
updated: 2026-04-05
tags: [memory, active, hooks, routing, governance]
---

# Active Memory Capture Routing Contract

The active-memory layer is the operational ingest plane for OPT's reference-memory system.
It captures hook-visible work, projects that work into generated ledgers and queues, and keeps fixed memory and evolving memory insulated from noisy auto-written updates.

## Capture Scope

1. Capture edit-like tool events that expose repository file paths through post-tool hook payloads.
2. Route captured work into one or more domains using touched-path heuristics.
3. Refresh generated active-memory views after each accepted capture event.
4. Keep legacy repo-memory imports visible through the manifest-backed catalog under `active-memory/legacy-repo-memory/`.

## Routing Rules

1. `control`
   - `src/robot_grasp/robotics/control/`
   - controller tests and closely related force-intent paths
2. `runtime`
   - `src/robot_grasp/simulator/`
   - `src/robot_grasp/ui/runtime/physics/`
   - runtime sample and physics-thread tests
3. `sensor`
   - `src/robot_grasp/robotics/sensing/`
   - sensor-model data and sensor tests
4. `ui`
   - `src/robot_grasp/ui/dashboard/`
   - `src/robot_grasp/ui/runtime/shared/`
   - dashboard and shared-state tests
5. `optimization`
   - `src/robot_grasp/optimization/`
   - `run/optimization/`
   - optimization tests
6. `aopt`
   - `.github/`
   - `docs/reference/`
   - `docs/simulator-usage/`
   - `run/architecture/`
   - agentic and hook test surfaces

If a capture event touches multiple domains, route it to the cross-cutting consolidation path first.

## Non-Goals

1. Do not auto-promote captured work directly into fixed memory.
2. Do not auto-rewrite evolving-memory notes from hooks.
3. Do not treat missing test output as successful validation.
4. Do not mutate the external `/memories/repo` store from repository code.

## Consolidation Path

1. Hook capture writes operational records into active-memory state and generated views.
2. Human or agent review moves stable understanding into evolving memory.
3. Only validation-backed, repeated, or contract-bearing knowledge is promoted into fixed memory.
4. Historical evidence belongs in `docs/reference/30_reviews/` or program notes, not in the hook ledger.

## Legacy Repo Memory Rule

`/memories/repo` is now a legacy machine-oriented source.
The canonical in-repo representation of that corpus is the manifest-backed import catalog under `docs/reference/50_memory/active-memory/legacy-repo-memory/`.
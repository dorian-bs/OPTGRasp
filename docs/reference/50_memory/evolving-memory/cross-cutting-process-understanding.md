---
type: memory
memory-class: evolving
specialization: cross-cutting
status: active
updated: 2026-04-05
confidence: medium
promotion-target: ../fixed-memory/development-and-data-storage-guidelines.md
tags: [memory, evolving, process, architecture]
---

# Cross-Cutting Process Understanding

## Current Process Model

1. Startup and orientation
   - Agent work starts from repository rules, module intent, code-map notes, and the shared memory system.
   - The memory layer adds one more pass: fixed guidance first, then evolving process understanding for the touched domain.
2. Runtime execution chain
   - UI or headless entrypoints resolve XML, scenario, controller, and sensor configuration.
   - `SharedState` carries operator intent and persistence-backed configuration between UI and physics execution.
   - `PhysicsThread` or headless runtime builds `PinchTask`, configures sensor processors, runs control and actuation, steps MuJoCo, and publishes telemetry.
3. Optimization execution chain
   - Optimization assembles search preferences in the UI or headless runner.
   - Candidate evaluation reuses the runtime stack instead of maintaining a separate simulation semantics path.
4. Governance and documentation chain
   - `.github` holds executable agentic governance and shared instructions.
   - `docs/reference` holds durable human-readable memory and architecture notes.
   - `30_reviews/` and `60_code-map/` provide the main evidence used to consolidate evolving memory into fixed memory.

## Verified Anchors

- Intent registry and generated module notes are the first-pass navigation layer for safe edits.
- `SharedState` remains the cross-thread contract boundary for UI and runtime.
- Optimization remains coupled to runtime semantics, not an independent physics abstraction.
- `.github` registry surfaces and `docs/reference/40_llm-workflow` mirrors must remain synchronized when agentic structure changes.

## Active Uncertainties

- Whether any specialization memory note will need a second split once one domain accumulates enough recurring patterns.
- Whether the memory layer should later gain generated dashboards or stay entirely hand-authored.

## Promotion Candidates

- The startup order of fixed-memory first, evolving-memory second appears stable enough to promote after one more usage cycle.
- The rule that optimization should inherit runtime semantics rather than fork them looks close to fixed-memory status, but should remain evidence-backed.
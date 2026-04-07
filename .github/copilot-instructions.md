# Copilot Instructions - OPT

## Priority

Treat this project as a realism-first robotics simulator for sim-to-real transfer.
When there is a tradeoff, preserve physical plausibility and deterministic behavior before convenience.

## Before Editing

1. Read the relevant domain doc in `docs/` (architecture, control, sensing, optimization).
2. Check guardrails and invariants from that doc.
3. Understand the module's role before changing it.

## While Editing

1. Keep changes small and explicit.
2. Prefer strict canonical values over alias fallback logic.
3. Keep bounded outputs and fallback semantics in control paths.
4. Keep thread-safe SharedState access patterns.
5. Use structured logging events for runtime diagnostics.

## After Editing

1. Run focused tests for touched behavior (see `docs/testing.md`).
2. Update docs when behavior contracts change.

## Avoid

1. Silent behavior changes in sensing/control math.
2. Hidden compatibility shims that increase long-term complexity.
3. UI-thread and physics-thread contract violations.
4. Print-based runtime diagnostics in critical flows.

# Copilot Instructions — OPT

Realism-first robotics simulator for sim-to-real transfer.
When there is a tradeoff, preserve physical plausibility and determinism before convenience.

## Before Editing
1. Read relevant domain doc in `docs/` (architecture, control, sensing, optimization).
2. Understand the module's role and invariants before changing it.

## While Editing
1. Keep changes small and explicit.
2. Keep force-control outputs bounded with explicit fallback.
3. Keep thread-safe SharedState access patterns.
4. Use structured logging (`log_event()`), not print().

## After Editing
1. Run focused tests for the touched subsystem (see `CLAUDE.md`).
2. Update docs when behavior contracts change.

## Avoid
1. Silent behavior changes in sensing/control math.
2. Hidden compatibility shims.
3. UI/physics thread-contract violations.

# Copilot Instructions - OPT

## Priority

Treat this project as a realism-first robotics simulator for sim-to-real transfer.
When there is a tradeoff, preserve physical plausibility and deterministic behavior before convenience.

## Before Editing

1. Read module intent from docs/reference/60_code-map/module-intent-registry.json.
2. Check architecture links in docs/reference/60_code-map/app-development-code-map.md.
3. Confirm touched module guardrails in generated module notes.
4. Resolve agentic governance surfaces in .github/agentic-assets-registry.md.

## While Editing

1. Keep changes small and explicit.
2. Prefer strict canonical values over alias fallback logic.
3. Keep bounded outputs and fallback semantics in control paths.
4. Keep thread-safe SharedState access patterns.
5. Use structured logging events for runtime diagnostics.

## After Editing

1. Run focused tests for touched behavior.
2. For architecture-level changes, regenerate code-map notes:
   bash src/scripts/generate_obsidian_map.sh
3. Update docs/reference notes when behavior contracts or intent contracts changed.

## Avoid

1. Silent behavior changes in sensing/control math.
2. Hidden compatibility shims that increase long-term complexity.
3. UI-thread and physics-thread contract violations.
4. Print-based runtime diagnostics in critical flows.

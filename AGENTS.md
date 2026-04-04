# AGENTS - OPT Repository Operating Contract

This file is the repository-level execution contract for autonomous coding agents.
Use it as the first instruction surface before making changes.

## Mission

Optimize tactile grasp simulation for realistic sim-to-real transfer.

Primary objective order:
1. Physical and control realism.
2. Deterministic runtime behavior.
3. Performance and developer velocity.
4. Convenience and compatibility scaffolding.

## Non-Negotiable Invariants

1. Do not reduce realism in sensing/control pipelines for superficial speed gains.
2. Keep force-control outputs bounded and fallback behavior explicit.
3. Preserve lock-safe UI/physics interactions through SharedState.
4. Preserve deterministic scenario synchronization and reset lifecycle behavior.
5. Keep XML path/string loading behavior consistent.

## Fast Navigation Surfaces

1. docs/simulator-usage/simulator-architecture.md
2. docs/simulator-usage/sensor-modeling.md
3. docs/simulator-usage/control-modeling.md
4. docs/reference/60_code-map/app-development-code-map.md
5. docs/reference/60_code-map/module-intent-registry.json
6. .github/agentic-assets-registry.md

## Recommended Execution Loop

1. Resolve touched modules in docs/reference/60_code-map/modules.
2. Check module intent and guardrails before editing.
3. Implement smallest coherent batch.
4. Run focused tests for touched invariants.
5. Update docs/reference when behavior contracts or intent contracts change.

## Logging Contract

Use centralized runtime logging via:
- robot_grasp.config.runtime_logging.configure_runtime_logging
- robot_grasp.config.runtime_logging.log_event

Environment controls:
- OPT_LOG_LEVEL (default INFO)
- OPT_LOG_FORMAT (text or json)
- OPT_LOG_FILE (optional path)
- OPT_RUN_ID (optional externally supplied run id)

## Test Guidance

Minimum control/runtime safety checks for control or physics changes:

python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q

Minimum UI/shared-state checks for dashboard/state changes:

python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q

## Obsidian Map Regeneration

After architecture-impacting changes:

bash src/scripts/generate_obsidian_map.sh

This regenerates module notes and intent coverage in docs/reference/60_code-map.

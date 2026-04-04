---
type: reference
status: active
updated: 2026-04-04
tags: [llm, workflow, control, runtime, context]
---

# Shared Context For Controller Overhaul Batches

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. .github/instructions/python-documentation-convention.instructions.md
4. docs/reference/60_code-map/module-intent-registry.json
5. docs/reference/60_code-map/app-development-code-map.md
6. docs/reference/60_code-map/modules/robot_grasp__robotics__control__defaults.md
7. docs/reference/60_code-map/modules/robot_grasp__robotics__control__force_intent.md
8. docs/reference/60_code-map/modules/robot_grasp__robotics__control__pid.md
9. docs/reference/60_code-map/modules/robot_grasp__robotics__control__mpc.md
10. docs/reference/60_code-map/modules/robot_grasp__ui__runtime__physics__mixins__control_lifecycle.md
11. docs/reference/60_code-map/modules/robot_grasp__ui__runtime__physics__mixins__actuation.md
12. docs/reference/60_code-map/modules/robot_grasp__ui__dashboard__interaction__controls.md
13. docs/simulator-usage/simulator-architecture.md
14. docs/simulator-usage/control-modeling.md
15. docs/simulator-usage/sensor-modeling.md
16. docs/simulator-usage/test-coverage-map.md

## Global Controller Guardrails

1. Preserve realism-first force-control behavior and deterministic runtime semantics.
2. Keep bounded outputs and explicit fallback behavior in PID and MPC paths.
3. Preserve lock-safe SharedState interaction between UI and physics thread paths.
4. Avoid silent behavior changes; mark all intentional behavior changes explicitly.
5. Use structured runtime logging in runtime-critical paths.
6. Prefer strict canonical values over permissive fallback aliasing.

## Intentional Behavior Change Policy

Intentional behavior change is allowed only when all are true:

1. The change is explicitly labeled as intentional.
2. The rationale aligns with realism-first and deterministic behavior goals.
3. Impact and risks are documented.
4. Focused tests for touched behavior are run and reported.

## Batch Execution Rules

1. Execute one prompt file per batch.
2. Keep each batch small and coherent; avoid mixed objectives.
3. Treat failing focused tests as blockers unless the prompt explicitly allows staged fixes.
4. Keep branch diff focused to the batch objective and avoid unrelated cleanup.

## Required Validation Baseline

Run the relevant subset per batch, and always include control safety checks when control math changes:

- python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

For UI or SharedState-affecting batches, include:

- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

For broad controller/routing changes, include full control/runtime related tests:

- python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

If architecture-level module boundaries change:

- bash src/scripts/generate_obsidian_map.sh

## Required Batch Report

Every batch report must include:

1. Objective and whether behavior change is intentional or non-behavioral.
2. Files changed and why.
3. Tests run with results.
4. Risks and follow-up actions.
5. Recommended next batch prompt.

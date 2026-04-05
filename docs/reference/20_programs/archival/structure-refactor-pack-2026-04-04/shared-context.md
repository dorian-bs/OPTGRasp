---
type: reference
status: active
updated: 2026-04-04
tags: [llm, workflow, refactor, context]
---

# Shared Context For Structure Refactor Waves

Use this context block in every standalone wave window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. docs/reference/60_code-map/module-intent-registry.json
4. docs/reference/60_code-map/app-development-code-map.md
5. docs/reference/60_code-map/modules/robot_grasp__ui__dashboard__mixins__optimization.md
6. docs/reference/60_code-map/modules/robot_grasp__ui__dashboard__mixins__controls.md
7. docs/reference/60_code-map/modules/robot_grasp__ui__runtime__shared__state.md
8. docs/reference/60_code-map/modules/robot_grasp__simulator__pinch_task.md
9. docs/simulator-usage/simulator-architecture.md
10. docs/simulator-usage/control-and-robot-onboarding.md
11. docs/simulator-usage/sensor-modeling.md
12. docs/simulator-usage/control-modeling.md
13. docs/simulator-usage/optimization-and-validation.md
14. docs/simulator-usage/test-coverage-map.md
15. src/robot_grasp/config/paths.py

## Global Refactor Constraints

1. Keep realism-first behavior in sensing and control pipelines.
2. Keep deterministic runtime behavior and explicit fallback semantics.
3. Preserve lock-safe SharedState read and write patterns.
4. Prefer explicit canonical values over compatibility aliasing unless safety critical.
5. Use structured runtime logging in runtime-critical paths.
6. No directories with only one Python file.

## No Single-File Folder Rule

Before finalizing a wave, run this check and fix any violations:

- find src/robot_grasp -type d | while read d; do n=$(find "$d" -maxdepth 1 -type f -name '*.py' | wc -l | tr -d ' '); if [ "$n" = "1" ]; then echo "$d"; fi; done

Also apply the same logic under src/tests after wave 5A.

## Import Rewrite Safety

1. Rewrite imports atomically in source and tests.
2. Remove stale module path references with a repository search.
3. Update package init exports only when necessary and keep them explicit.
4. Avoid temporary compatibility shims for 1B and 4B waves.

## Required Validation Baseline

Run wave-specific tests from each prompt plus these guards when relevant:

- python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

If architecture-level module boundaries changed, regenerate maps:

- bash src/scripts/generate_obsidian_map.sh

## Required Wave Report

Each wave result should include:

1. Files moved, renamed, created, deleted.
2. Import paths changed and why.
3. Tests run and outcomes.
4. Residual risks and follow-up actions.

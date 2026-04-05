---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, refactor, tests, structure]
decision: 5A
---

# Prompt 5A - Test Tree Domain Reorganization

## Prompt Text

You are executing OPT structure refactor choice 5A.

Objective:
- Reorganize tests into domain-based folders after source-level refactors stabilize.
- Keep test intent clear and navigable.
- Preserve coverage of realism, determinism, and thread-safety invariants.

Mandatory context:
- Read docs/reference/40_llm-workflow/structure-refactor-pack-2026-04-04/shared-context.md first.

Precondition:
- Confirm source migrations from earlier waves are already merged or present in this branch.
- If not, stop and report the specific missing refactor baseline before continuing.

Primary scope:
- src/tests/ all test files
- docs/simulator-usage/test-coverage-map.md if grouping labels change

Rules:
1. Create domain folders only when each folder will contain at least three test files.
2. Keep very small singleton categories at src/tests root or merge into an existing domain folder.
3. Do not weaken safety-critical tests for control, runtime, sensing, and shared state.
4. Keep test names descriptive and aligned with the module under test.
5. Keep pytest discovery behavior unchanged.

Suggested domain groups (only if group has at least three files):
- control
- runtime
- dashboard
- optimization
- sensing
- scenarios
- simulator
- robots
- contracts

Implementation checklist:
1. Build a move plan from flat files to domain groups.
2. Move files with git-aware path changes and keep names stable where possible.
3. Update any intra-test imports and path assumptions.
4. Update developer docs if test locations changed materially.
5. Verify there are no folders with under three Python files.

Validation commands:
- python -m pytest src/tests -q
- python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

Exit criteria:
1. Test tree is easier to navigate by domain.
2. No folder in src/tests contains exactly under three Python test files.
3. Safety-critical runtime and control tests still pass.
4. Full suite under src/tests passes.

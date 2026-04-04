---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, refactor, runtime, shared-state, persistence]
decision: 2A
---

# Prompt 2A - SharedState Persistence Extraction

## Prompt Text

You are executing OPT structure refactor choice 2A.

Objective:
- Extract persistence and storage responsibilities out of SharedState.
- Keep SharedState in-memory state contract stable.
- Preserve existing persistence payload compatibility where required by current runtime contracts.

Mandatory context:
- Read docs/reference/40_llm-workflow/structure-refactor-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/ui/runtime/shared/state.py
- src/robot_grasp/ui/runtime/shared/defaults.py
- src/robot_grasp/config/paths.py
- src/robot_grasp/ui/dashboard/analysis/persistence.py
- src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py
- src/tests/test_shared_state_controller_io.py
- src/tests/test_runtime_sample_queue.py

Target outcome:
- SharedState remains the central state object for cross-thread mutable runtime fields.
- File I/O and JSON serialization logic move into dedicated persistence modules.
- New persistence package must have at least two Python files.

Suggested target tree (adapt to concrete split):
- src/robot_grasp/ui/runtime/shared/state.py
- src/robot_grasp/ui/runtime/shared/defaults.py
- src/robot_grasp/ui/runtime/shared/persistence/ with at least two files, for example:
  - json_store.py
  - profile_store.py
  - setup_recipe_store.py
  - preferences_store.py
  - optimization_result_store.py

Rules:
1. Do not fully redesign SharedState field ownership in this wave.
2. Keep lock discipline and thread-safe boundaries explicit.
3. Keep runtime persistence root and migration logic consistent with config paths contract.
4. Keep behavior deterministic and avoid hidden fallback coercions.
5. Do not create any folder under three Python files.

Implementation checklist:
1. Classify methods in SharedState into in-memory state versus persistence I/O.
2. Move persistence methods into dedicated modules with clear naming.
3. Keep SharedState public API stable by delegating to persistence helpers.
4. Update callsites and tests to new internal structure as needed.
5. Ensure persistence schema versioning and normalization behavior remain explicit.

Validation commands:
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_runtime_sample_queue.py -q
- python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_dashboard_debug_panel.py -q

Exit criteria:
1. SharedState file size and responsibility scope are reduced.
2. Persistence logic is modular and testable.
3. No race-prone lock usage regressions are introduced.
4. No new folder contains exactly under three Python file.
5. Tests above pass.

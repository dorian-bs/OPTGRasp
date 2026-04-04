---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, refactor, dashboard, ui]
decision: 1B
---

# Prompt 1B - Dashboard Direct Reorganization

## Prompt Text

You are executing OPT structure refactor choice 1B.

Objective:
- Perform direct dashboard module migration and rename now, without temporary compatibility wrappers.
- Keep behavior stable while improving tree readability and naming consistency.

Mandatory context:
- Read docs/reference/40_llm-workflow/structure-refactor-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/ui/dashboard/manager.py
- src/robot_grasp/ui/dashboard/mixins/controls.py
- src/robot_grasp/ui/dashboard/mixins/optimization.py
- src/robot_grasp/ui/dashboard/mixins/layout.py
- src/robot_grasp/ui/dashboard/mixins/plotting.py
- src/robot_grasp/ui/dashboard/mixins/persistence.py
- src/robot_grasp/ui/dashboard/mixins/camera.py
- src/robot_grasp/ui/dashboard/mixins/runtime.py
- src/robot_grasp/optimization/headless_runner.py
- tests importing dashboard mixin modules

Target outcome:
- Replace the mixins folder monolith layout with feature-oriented packages.
- Do not create a folder unless it will contain at least two Python files at completion.
- Keep UIManager composition understandable and explicit.

Suggested target tree (adapt if needed, but keep no-single-file-folder rule):
- src/robot_grasp/ui/dashboard/manager.py
- src/robot_grasp/ui/dashboard/helpers/
- src/robot_grasp/ui/dashboard/controls/ with at least two files
- src/robot_grasp/ui/dashboard/optimization/ with at least two files
- src/robot_grasp/ui/dashboard/layout/ with at least two files
- src/robot_grasp/ui/dashboard/plotting/ with at least two files
- src/robot_grasp/ui/dashboard/persistence/ with at least two files
- src/robot_grasp/ui/dashboard/camera/ with at least two files
- src/robot_grasp/ui/dashboard/runtime/ with at least two files

Rules:
1. Directly migrate imports and tests in this wave.
2. Remove stale paths from source, tests, and docs references.
3. Preserve DearPyGui thread rules and SharedState locking boundaries.
4. Keep runtime event and reset semantics unchanged.
5. Maintain deterministic optimization and previous-run overlay behavior.

Implementation checklist:
1. Build migration map old module path to new module path.
2. Move and split by coherent responsibilities, not by arbitrary line counts.
3. Update UIManager imports and class composition ordering only when needed.
4. Update headless runner imports if it still reuses UI logic.
5. Rewrite tests and mocks targeting old module paths.
6. Run repository search for old path residues and clear all of them.

Validation commands:
- python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_ui_sensor_override_updates.py src/tests/test_ui_previous_run_pin.py src/tests/test_ui_previous_run_time_alignment.py -q
- python -m pytest src/tests/test_optimization_evolution_plot_data.py src/tests/test_optimization_family_selector.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_scale_normalization.py src/tests/test_optimization_scenario_sampling.py -q

Exit criteria:
1. New dashboard tree is feature-grouped and navigable.
2. No new folder contains exactly one Python file.
3. No stale import path to the old dashboard mixin modules remains.
4. Tests above pass.

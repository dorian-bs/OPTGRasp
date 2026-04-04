---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, refactor, sensing, naming]
decision: 4B
---

# Prompt 4B - Sensing Direct Rename

## Prompt Text

You are executing OPT structure refactor choice 4B.

Objective:
- Apply direct sensing module renames now.
- Rewrite imports immediately in source and tests.
- Improve naming clarity without reducing empirical realism behavior.

Mandatory context:
- Read docs/reference/40_llm-workflow/structure-refactor-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/robotics/sensing/defaults.py
- src/robot_grasp/robotics/sensing/models.py
- src/robot_grasp/robotics/sensing/factory.py
- src/robot_grasp/robotics/sensing/presets.py
- src/robot_grasp/robotics/sensing/utils.py
- src/robot_grasp/robotics/sensing/tip_xml_library.py
- src/robot_grasp/robotics/sensing/__init__.py
- all source and test files importing these modules

Required naming direction:
- Replace generic module names with domain-specific names.
- Example rename map that can be adopted directly or refined:
  - defaults.py -> sensor_defaults.py
  - models.py -> sensor_models.py
  - factory.py -> sensor_factory.py
  - presets.py -> sensor_family_presets.py
  - utils.py -> sensor_data_utils.py
  - tip_xml_library.py -> tip_xml_templates.py

Rules:
1. This wave uses direct renames, not compatibility alias files.
2. Preserve empirically grounded sensor behavior and fallback semantics.
3. Keep saturation, noise, and calibration contracts explicit.
4. Update init exports to reflect canonical naming.
5. Do not create any folder with under three Python files.

Implementation checklist:
1. Finalize rename map before editing.
2. Rename files and update all imports in src and tests.
3. Update module docstrings and collaborator references to new names.
4. Search for stale old-module references and remove all of them.
5. Run targeted sensing and dependent runtime tests.

Validation commands:
- python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_global_toggles.py src/tests/test_sensor_sign_inference.py -q
- python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

Exit criteria:
1. New sensing names are descriptive and consistent.
2. No stale imports to old sensing module names remain.
3. Sensor realism behavior and fallback contracts are unchanged.
4. No new folder contains exactly under three Python files.
5. Tests above pass.

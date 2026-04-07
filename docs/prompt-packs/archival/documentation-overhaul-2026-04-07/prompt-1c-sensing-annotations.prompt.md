---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, sensing, docstrings, type-annotations]
decision: 1C
---

# Prompt 1C — Sensing Annotations

## Prompt Text

You are executing documentation overhaul batch 1C.

Prerequisite: None (Phase 1 — can run immediately).

Objective:
- Bring all 12 files in `robotics/sensing/` to full documentation compliance.
- Replace ~35 "Execute X" placeholder docstrings with meaningful descriptions.
- Add type annotations to all function signatures, especially in `utils.py` and `geometry.py`.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/sensing.md` for domain context (sensor model families, sign conventions).

Primary scope:
- `src/robot_grasp/robotics/sensing/__init__.py` (VERIFY)
- `src/robot_grasp/robotics/sensing/calibration.py` (MINOR MODIFY — verify compliance)
- `src/robot_grasp/robotics/sensing/constants.py` (VERIFY)
- `src/robot_grasp/robotics/sensing/defaults.py` (VERIFY)
- `src/robot_grasp/robotics/sensing/factory.py` (MODIFY — replace 4 placeholder docstrings, add return types)
- `src/robot_grasp/robotics/sensing/geometry.py` (MAJOR MODIFY — add all type annotations)
- `src/robot_grasp/robotics/sensing/models.py` (MAJOR MODIFY — replace 12 placeholder docstrings, add return types)
- `src/robot_grasp/robotics/sensing/presets.py` (MODIFY — replace 3 placeholder docstrings)
- `src/robot_grasp/robotics/sensing/sign_inference.py` (MINOR MODIFY — add types to private helpers)
- `src/robot_grasp/robotics/sensing/tip_xml_library.py` (MODIFY — add docstrings to ~10 private helpers)
- `src/robot_grasp/robotics/sensing/utils.py` (MAJOR MODIFY — add all type annotations, replace 2 placeholders)
- `src/robot_grasp/robotics/sensing/xml_injection.py` (VERIFY — likely compliant)

## Detailed Task List

### sensing/models.py — HIGHEST PRIORITY
This file has 12 "Execute X" placeholders across 3 sensor classes. Each sensor class
(`IdealSensor`, `AnalyticalPneumaticSensor`, `SurrogateSensor`) has 4 methods with
placeholder docstrings: `read()`, `infer_force()`, `signal_vector()`, `reset()`.

For each, write a meaningful docstring that describes:
- What the method does in THIS sensor model's context
- What inputs it reads from (for `read()`: which `data` fields)
- What it returns and the physical units

Example replacements:
- `IdealSensor.read()`: "Read raw touch sensor data directly from MuJoCo sensordata without processing"
- `AnalyticalPneumaticSensor.read()`: "Read contact geometry and compute pneumatic tip response using analytical N1 equations"
- `SurrogateSensor.read()`: "Read contact geometry and compute force estimate using MLP surrogate network"
- `BaseSensor.infer_force()`: "Infer scalar force from the current sensor state for control feedback"
- `BaseSensor.signal_vector()`: "Return the full signal vector for diagnostic logging"
- `BaseSensor.reset()`: "Clear internal sensor state for a new episode"

Also add return type annotations: `read() -> None`, `infer_force() -> float`,
`signal_vector() -> np.ndarray`, `reset() -> None`.

### sensing/factory.py
Replace 4 placeholders:
1. `infer_sensor_family()` — describe what sensor family detection does.
2. `infer_is_ac_model()` — describe AC model detection.
3. `infer_is_passive_model()` — describe passive model detection.
4. `infer_default_sensor_context()` — describe context inference from XML.

Add return type annotations to `build_sensor_processor` and `get_or_build`.

### sensing/geometry.py
Add type annotations to ALL 5 public functions — parameters and return types.
These deal with sensor tip geometry: `surface_projection_xy`, `is_right_tip_sensor`,
`sensor_tip_radius_m`, `sensor_tip_length_m`, `sensor_surface_half_length_m`.

### sensing/utils.py
Add type annotations to ALL 7 functions — this file currently has zero annotations.
Replace 2 placeholder docstrings: `list_sensor_model_options`, `resolve_sensor_model_mat_path`.

### sensing/presets.py
Replace 3 placeholders: `sensor_preset_for_model`, `recommended_model_for_sensor`,
`auto_sensor_overrides_for_xml`.

### sensing/tip_xml_library.py
Add docstrings to ~10 private helper functions. At 679 lines, this is the largest
sensing file. Focus on helpers that contain non-obvious logic:
- `_normalize_family`, `_normalize_tip_body_type`, `_resolve_material_profile`
- `_apply_material_profile_defaults`, `_apply_parametric_geometry`
- `_default_params`, `_inject_scalar_model_fields`
- `_template_and_params_overrides`, `_resolve_template`

## Validation

```bash
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q
```

## Deliverables

1. 12 files with full compliance.
2. ~35 placeholder docstrings replaced with meaningful descriptions.
3. `utils.py` and `geometry.py` fully type-annotated.
4. All sensor model `read()`, `infer_force()`, `signal_vector()`, `reset()` methods have meaningful docstrings specific to each sensor family.

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.

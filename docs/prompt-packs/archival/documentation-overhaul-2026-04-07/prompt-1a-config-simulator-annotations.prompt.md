---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, config, simulator, docstrings, type-annotations]
decision: 1A
---

# Prompt 1A — Config + Simulator Annotations

## Prompt Text

You are executing documentation overhaul batch 1A.

Prerequisite: None (Phase 1 — can run immediately).

Objective:
- Bring all 13 files in `config/` and `simulator/` to full documentation compliance.
- Replace boilerplate module docstrings with file-specific content.
- Add type annotations to all function signatures.
- Fix inaccurate "Key collaborators" sections.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.

Primary scope:
- `src/robot_grasp/config/__init__.py` (MINOR MODIFY — fix duplicated collaborator entry)
- `src/robot_grasp/config/paths.py` (MINOR MODIFY — annotate constants if ambiguous)
- `src/robot_grasp/config/runtime_logging.py` (MINOR MODIFY — already near-perfect, verify)
- `src/robot_grasp/config/scenarios/__init__.py` (MINOR MODIFY — verify)
- `src/robot_grasp/config/scenarios/models.py` (MODIFY — fix inaccurate collaborators, convert `Optional` to `X | None`)
- `src/robot_grasp/config/scenarios/catalog.py` (MINOR MODIFY — verify)
- `src/robot_grasp/config/scenarios/runtime.py` (MODIFY — add `-> None` to `configure()`, add `__init__` docstring, convert `Optional` to `X | None`, add inline comments to channel mirroring logic)
- `src/robot_grasp/config/xml/__init__.py` (MINOR MODIFY — consider adding `__all__`)
- `src/robot_grasp/config/xml/builder.py` (MODIFY — add docstrings to 4 private helpers, add return type to `_iter_target_object_geoms`, make module docstring file-specific)
- `src/robot_grasp/config/xml/parser.py` (MAJOR MODIFY — add type annotations to 5 unannotated functions, make module docstring file-specific)
- `src/robot_grasp/simulator/__init__.py` (MINOR MODIFY — verify)
- `src/robot_grasp/simulator/contact_analysis.py` (MODIFY — add type annotations to all method signatures, add return types)
- `src/robot_grasp/simulator/pinch_task.py` (MODIFY — complete `__init__` docstring for all 8 params, add type annotations to public API methods)

## Detailed Task List

### config/scenarios/models.py
1. Fix "Key collaborators" — remove `ROOT_DIR` and `log_event` (neither is imported).
2. Replace `Optional[X]` with `X | None` (2 fields in dataclasses).
3. Remove unused `Optional` import if present.

### config/scenarios/runtime.py
1. Add `-> None` return type to `configure()`.
2. Add docstring to `__init__()`.
3. Convert `Optional[RobotBinding]` to `RobotBinding | None`.
4. Add 2-3 inline comments to the channel mirroring logic in `sample()` (lines ~86-119) explaining the `_j1`/`_j2` suffix fallback strategy.

### config/xml/builder.py
1. Refresh "Role in runtime architecture" to be specific to XML building/caching.
2. Add docstrings to `_filter_sensor_block`, `_object_body_has_free_joint`, `_iter_target_object_geoms`, `_inject_object_material_params`.
3. Add return type `-> Iterator[ET.Element]` to `_iter_target_object_geoms`.
4. Add comment explaining the token list `("cube", "object", "payload", "target")` in `_iter_target_object_geoms`.

### config/xml/parser.py
1. Refresh "Role in runtime architecture" to be specific to XML path resolution and parsing.
2. Add type annotations to: `parse_xml_root`, `read_custom_numerics`, `_is_relative_path`, `prepare_xml_string_for_loading`, `detect_soft_touch_sensor_names`.
3. Add a brief docstring to the nested `_walk_body` closure.

### simulator/contact_analysis.py
1. Add type annotations to `__init__` parameters: `model: mujoco.MjModel`, `data: mujoco.MjData`, `sensor_site_body_ids: dict[str, int]`.
2. Add return type annotations to all public methods.

### simulator/pinch_task.py
1. Complete `PinchTaskEnv.__init__` docstring — document all 8 parameters.
2. Add type annotations to `reset()`, `step()`, `step_physics()`, `clear_sensor_context()`.

## Validation

```bash
python -m pytest src/tests/test_xml_builder.py src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py -q
```

## Deliverables

1. 13 files in `config/` and `simulator/` with full docstring and type annotation compliance.
2. Zero placeholder docstrings remaining in these files.
3. All module docstrings file-specific (no shared boilerplate).

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.

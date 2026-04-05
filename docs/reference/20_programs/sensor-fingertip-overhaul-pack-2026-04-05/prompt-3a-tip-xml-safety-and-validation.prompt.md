---
type: prompt
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, safety, xml]
---

# Prompt 3A — Tip XML Safety & Validation

## Objective

Add pre-render validation to tip XML template rendering, close the legacy config key detection gap,
fix the asset file typo, and add voltage bounds documentation.

## Pre-Reads

1. [shared-context.md](./shared-context.md) — full architecture and file map
2. /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md — findings F6, F7, F8, F9

## Scope

Files to edit:
- `src/robot_grasp/robotics/sensing/tip_xml_library.py`
- `src/robot_grasp/robotics/sensing/defaults.py`
- `data/assets/mesh/fingeritp.obj` → rename to `data/assets/mesh/fingertip.obj`
- `data/assets/mesh/fingeritp.mtl` → rename to `data/assets/mesh/fingertip.mtl` (if exists)

Files to create:
- New test file or tests in existing file for template validation.

## Tasks

### Task 1: Replace _SafeFormatDict silent swallow with validation — P1

**Problem:** `_SafeFormatDict.__missing__` returns `{key_name}` for missing template parameters.
MuJoCo may silently misparse these literals as attribute values.

**Required fix:**
1. Keep `_SafeFormatDict` for backward compatibility in case custom user templates have intentionally unfilled parameters.
2. Add a `_validate_rendered_fragment(xml_str: str, family: str)` function that scans the rendered
   output for remaining `{...}` patterns and logs a structured warning via `log_event()`:
   ```python
   import re
   from robot_grasp.config.runtime_logging import log_event

   _UNFILLED_PLACEHOLDER_PATTERN = re.compile(r'\{[a-z_][a-z0-9_]*\}', re.IGNORECASE)

   def _validate_rendered_fragment(xml_str: str, family: str) -> list[str]:
       matches = _UNFILLED_PLACEHOLDER_PATTERN.findall(xml_str)
       if matches:
           log_event("tip_xml_unfilled_placeholders", family=family, placeholders=matches)
       return matches
   ```
3. Call `_validate_rendered_fragment()` at the end of `render_tip_xml_fragment()` before returning.
4. Do NOT raise an error — just log. This preserves existing behavior while making issues visible.

### Task 2: Close legacy config key validation gap in nested families — P1

**Problem:** `_REMOVED_PROFILE_KEYS` are checked at top-level and in `xml`/`tip_xml` containers,
but NOT inside `families.{family}.params` nested dicts.

**Required fix:**
1. In `_template_and_params_overrides()`, after `_merge_params()` calls for family params, add a check:
   ```python
   merged_legacy = set(params.keys()) & set(_REMOVED_PROFILE_KEYS)
   if merged_legacy:
       raise ValueError(
           f"Legacy tip profile fields found in nested config: {', '.join(sorted(merged_legacy))}. "
           "Use tip_material_profile only."
       )
   ```
2. Place this check after ALL merge operations but before return.

### Task 3: Fix asset file typo — P2

**Problem:** `data/assets/mesh/fingeritp.obj` and the code reference both use "fingeritp" (typo).

**Required fix:**
1. Rename `data/assets/mesh/fingeritp.obj` → `data/assets/mesh/fingertip.obj`
2. If `data/assets/mesh/fingeritp.mtl` exists, rename to `data/assets/mesh/fingertip.mtl`
3. Update the `mtllib` reference inside the .obj file from `fingeritp.mtl` to `fingertip.mtl`
4. Update `tip_xml_library.py` L24: change `"fingeritp.obj"` to `"fingertip.obj"`

**⚠️ Confirm with user before renaming files** — this affects any external reference to the mesh.

### Task 4: Add DEFAULT_ANALYTICAL_MAX_VOLTAGE_V documentation — P2

**Problem:** No upper voltage bound by default; users may not realize the analytical model
can produce arbitrarily large voltages during optimization search.

**Required fix:**
1. Add a comment above `DEFAULT_ANALYTICAL_MAX_VOLTAGE_V = None` in defaults.py:
   ```python
   # Maximum voltage bound for analytical N1 model. None = unbounded.
   # When used in optimization search, consider setting an explicit upper bound
   # (e.g. 5.0 V for typical pneumatic sensors) to prevent unrealistic candidates.
   ```
2. Add a `DEFAULT_ANALYTICAL_RECOMMENDED_MAX_VOLTAGE_V = 5.0` constant for reference.
3. In the `ANALYTICAL_SENSOR_DEFAULTS` grouped dict, add the recommended max as an informational key.

## Validation

### New Tests

1. **test_rendered_fragment_reports_unfilled_placeholders:**
   - Render a template with a custom template that has an unknown `{bogus_key}` placeholder.
   - Assert `_validate_rendered_fragment()` returns `["{bogus_key}"]`.

2. **test_legacy_key_in_nested_family_params_raises:**
   - Call `render_tip_xml_fragment()` with config `{"tip_xml": {"families": {"A2": {"contact_profile": "foo"}}}}`.
   - Assert `ValueError` is raised mentioning `contact_profile`.

3. **test_default_fragment_has_no_unfilled_placeholders:**
   - Render default fragments for all families (IDEAL, P1, N1, A2) × both body types.
   - Assert no unfilled placeholders in any output.

### Regression
```bash
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py -q
```

## Constraints

- Do NOT change XML rendering behavior — only add observability (logging).
- Do NOT make the unfilled placeholder check raise errors by default (would break custom templates).
- The asset rename requires filesystem operations; confirm with user first.

## Definition of Done

- [ ] `_validate_rendered_fragment()` logs unfilled placeholders after rendering.
- [ ] Legacy config keys are caught in nested `families.{family}.params`.
- [ ] Asset file renamed from `fingeritp` to `fingertip` with code reference updated.
- [ ] `DEFAULT_ANALYTICAL_MAX_VOLTAGE_V` has documentation comment and recommended bound.
- [ ] Three new tests pass; all existing tests pass.

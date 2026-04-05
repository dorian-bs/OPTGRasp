---
type: prompt
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, maintenance, dedup]
---

# Prompt 5A — Config Normalization Unification & Geometry Deduplication

## Objective

Eliminate duplicated tip geometry extraction logic between pinch_task.py and sensor mixin,
unify sensor config normalization into a single canonical function, and separate observation
metadata from sensor data in the observation dict.

## Pre-Reads

1. [shared-context.md](./shared-context.md) — full architecture and file map
2. /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md — findings F10, F11, F12, F15

## Scope

Files to edit:
- `src/robot_grasp/robotics/sensing/utils.py` (add shared geometry helpers)
- `src/robot_grasp/simulator/pinch_task.py` (delegate to shared helpers)
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (delegate to shared helpers)
- `src/robot_grasp/ui/runtime/physics/sensor_config.py` (route through single normalizer)

Files to read but NOT edit:
- `src/robot_grasp/robotics/sensing/factory.py` (normalization in build_sensor_processor)
- `src/robot_grasp/robotics/sensing/defaults.py` (default constants)

## Tasks

### Task 1: Extract shared tip geometry helpers into utils.py — P1

**Problem:** `_sensor_cfg_tip_radius_m` and `_sensor_cfg_tip_length_m` are duplicated between
pinch_task.py (~20 lines each) and sensor mixin (~30 lines each with additional nested lookups).

**Required fix:**
1. In `utils.py`, add two standalone functions:
   ```python
   def sensor_config_tip_radius_m(sensor_cfg: dict | None) -> float:
       """Extract tip radius from sensor config dict, falling back to defaults."""
       ...

   def sensor_config_tip_length_m(sensor_cfg: dict | None) -> float:
       """Extract tip length from sensor config dict, falling back to defaults."""
       ...
   ```
2. Logic: Try `tip_radius_m` / `tip_diameter_m` at top level, then in `tip_xml.params`, then default.
3. In pinch_task.py, replace `_sensor_tip_radius_m()` and `_sensor_tip_length_m()` with calls to
   `utils.sensor_config_tip_radius_m(self.sensor_configs.get(sensor_name, {}))`.
4. In sensor mixin, replace `_sensor_cfg_tip_radius_m()` and `_sensor_cfg_tip_length_m()` with
   calls to the shared utility. Keep the static method wrappers if needed for backward compat,
   but delegate to the shared function.
5. Add `sensor_config_tip_radius_m` and `sensor_config_tip_length_m` to `__init__.py` exports.

### Task 2: Unify sensor config normalization — P1

**Problem:** Sensor config normalization happens in three places:
- `sensor_config.py` `normalize_sensor_config()` — extracts model, channel, tip_body
- `factory.py` `build_sensor_processor()` — re-extracts model, channel, creates normalized_cfg
- `build_active_sensor_config()` — yet another model/channel extraction loop at the end

**Required fix:**
1. Keep `normalize_sensor_config()` in sensor_config.py as the single canonical entry point.
2. Ensure `normalize_sensor_config()` always:
   - Canonicalizes model via `canonical_sensor_model_name()`
   - Clamps channel to `max(0, int(...))`
   - Sets `processor` via `default_processor_for_model()`
   - Normalizes `tip_body` via `canonical_tip_body_type()`
3. In `build_sensor_processor()`, instead of re-doing model/channel extraction, accept the
   already-normalized config dict. Add a brief check that `cfg["model"]` exists but skip
   redundant canonicalization.
4. In the final loop of `build_active_sensor_config()` (lines ~130-155 of sensor_config.py),
   simplify to just call `normalize_sensor_config()` for any non-dict entries and remove the
   manual model/channel re-extraction.

**Constraint:** This is a refactor — outputs must be identical. No behavioral change.

### Task 3: Add observation metadata keys documentation — P2

**Problem:** pinch_task._get_observations() injects `__sensor_signals__`, `__contact_context__`,
and `__ideal_forces__` as dunder keys into the observation dict, mixing with actual sensor data.

**Required fix (documentation only, no structural change):**
1. In pinch_task.py, add a module-level constant documenting the reserved keys:
   ```python
   # Reserved observation dict keys for sensor metadata (not actual sensor readings).
   # Downstream consumers should filter these when iterating over sensor data.
   OBS_METADATA_KEYS = frozenset({"__sensor_signals__", "__contact_context__", "__ideal_forces__"})
   ```
2. Add a helper function:
   ```python
   def obs_sensor_data_only(obs: dict) -> dict:
       """Return observation dict with metadata keys removed."""
       return {k: v for k, v in obs.items() if k not in OBS_METADATA_KEYS}
   ```
3. Export `OBS_METADATA_KEYS` and `obs_sensor_data_only` from pinch_task.
4. Do NOT change the observation structure — this is forward documentation only.

## Validation

### New Tests

1. **test_shared_tip_radius_matches_pinch_task:**
   - Build various sensor configs with tip_radius_m, tip_diameter_m, nested params.
   - Assert `sensor_config_tip_radius_m(cfg)` matches the pinch_task implementation for each.

2. **test_shared_tip_length_matches_defaults:**
   - Assert `sensor_config_tip_length_m({})` returns `DEFAULT_TIP_LENGTH_M`.
   - Assert `sensor_config_tip_length_m({"tip_length_m": 0.08})` returns 0.08.

3. **test_normalize_sensor_config_is_idempotent:**
   - Normalize a config, then normalize the result again. Assert identical output.

4. **test_obs_metadata_keys_are_filtered:**
   - Build a mock obs dict with sensor data + dunder keys.
   - Assert `obs_sensor_data_only(obs)` contains only sensor keys.

### Regression
```bash
python -m pytest src/tests/test_sensor_physics_models.py src/tests/test_sensor_presets.py src/tests/test_sensor_global_toggles.py -q
```

## Constraints

- This is purely a dedup/maintenance refactor — no behavioral change.
- Do not change observation dict structure (add documentation/helpers only).
- Keep existing static methods as thin wrappers for backward compatibility if called externally.
- Normalize the canonical imports so both pinch_task and sensor mixin import from the same place.

## Definition of Done

- [ ] `sensor_config_tip_radius_m` and `sensor_config_tip_length_m` in utils.py.
- [ ] pinch_task and sensor mixin delegate to shared geometry helpers.
- [ ] Config normalization is canonical in one function with no redundant re-extraction.
- [ ] `OBS_METADATA_KEYS` and `obs_sensor_data_only` documented and exported.
- [ ] Four new tests pass; all existing tests pass.
- [ ] No behavioral change in any pipeline output.

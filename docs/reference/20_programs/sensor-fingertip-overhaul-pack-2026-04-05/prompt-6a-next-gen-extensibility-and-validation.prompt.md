---
type: prompt
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, extensibility, next-gen]
---

# Prompt 6A — Next-Gen Extensibility Surface & Full Validation

## Objective

Prepare the sensor system for next-generation multi-channel sensor families by adding an
extensibility onboarding surface, factory registry routing, multi-channel observation
support, a new family addition checklist test, and comprehensive validation sweep.

## Pre-Reads

1. [shared-context.md](./shared-context.md) — full architecture and file map
2. /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md — Recommendations 1-10
3. docs/simulator-usage/sensor-modeling.md — "Adding a New Family" workflow
4. docs/simulator-usage/paper-summary-hardman-2025.md — multi-channel sensor context

## Context: Why This Matters

Hardman et al. (2025) demonstrate that AC/EIT sensors (A1, A2, F1, F2, G1, R1) produce
1680+ channels per frame. The current pipeline assumes 1D scalar per tactile channel.
For next-gen families, the system needs:
- Multi-channel signal routing through the observation pipeline
- Family-aware dimensionality in the UI plotting surface
- New family onboarding that doesn't require touching 8+ files manually

## Scope

Files to edit:
- `src/robot_grasp/robotics/sensing/factory.py` (registry-driven routing)
- `src/robot_grasp/robotics/sensing/models.py` (multi-channel support)
- `src/robot_grasp/robotics/sensing/defaults.py` (onboarding constants)
- `src/robot_grasp/simulator/pinch_task.py` (multi-channel observation path)
- `docs/simulator-usage/sensor-modeling.md` (update onboarding workflow)

Files to create:
- `src/tests/test_sensor_onboarding_completeness.py` (onboarding checklist test)

## Tasks

### Task 1: Registry-driven factory routing — P1

**Problem:** factory.py uses `if/elif` chains testing model membership in set constants.
Adding a new family requires adding branches in multiple places.

**Required fix:**
1. In `build_sensor_processor()`, after model canonicalization, look up the family in
   `SENSOR_FAMILY_REGISTRY`:
   ```python
   from robot_grasp.robotics.sensing.defaults import SENSOR_FAMILY_REGISTRY

   spec = SENSOR_FAMILY_REGISTRY.get(requested_model)
   if spec is not None:
       builder = _FAMILY_BUILDERS.get(spec.canonical_name)
       if builder is not None:
           return builder(requested_model, normalized_cfg, data_dir, saturate_limits, strict_mode)
   ```
2. Create a `_FAMILY_BUILDERS` dict mapping family name to a builder function:
   ```python
   _FAMILY_BUILDERS = {
       "P1": _build_passive,
       "N1": _build_analytical,
       "A2": _build_surrogate,
   }
   ```
3. Extract the existing P1/N1/A2 construction logic into `_build_passive()`, `_build_analytical()`,
   `_build_surrogate()` private functions.
4. Keep the `ideal` base case as the top-of-function check (not in registry).
5. Keep the fallback-to-ideal at the bottom unchanged.

**Benefit:** Adding a new family = one registry entry + one builder function.

### Task 2: Multi-channel signal support in observation pipeline — P1

**Problem:** `pinch_task._get_observations()` only stores the scalarized `reading` in `obs[name]`.
The full signal vector is stored in `__sensor_signals__` metadata but not exposed in the primary
observation interface. This makes it impossible for controllers or fitness evaluators to access
multi-channel sensor data without digging into dunder keys.

**Required fix:**
1. Add a `signal_dim` property to `BaseSensor`:
   ```python
   @property
   def signal_dim(self) -> int:
       return 0  # Override in multi-channel sensors
   ```
   - SurrogateSensor: return `self.output_dim`
   - Others: return `1` (scalar sensors)

2. In pinch_task._get_observations(), for sensors with `signal_dim > 1`, also store the
   signal vector in a dedicated observation key:
   ```python
   if processor.signal_dim > 1:
       signal = processor.signal_vector()
       if signal.size > 0:
           obs[f"{name}__signal"] = signal
   ```
3. Document the `{name}__signal` convention in the `OBS_METADATA_KEYS` set (from prompt 5A):
   ```python
   # Pattern: {sensor_name}__signal — full multi-channel signal vector
   ```

**Constraint:** This is additive — existing scalar observation path is unchanged.

### Task 3: New family onboarding checklist test — P1

**Problem:** The "Adding a New Family" workflow in sensor-modeling.md lists 6 steps,
but there's no automated check that all steps are completed for existing families.

**Required fix:**
Create `src/tests/test_sensor_onboarding_completeness.py`:

```python
"""Verify that each registered sensor family has all required integration points."""

import pytest
from robot_grasp.robotics.sensing.defaults import (
    SENSOR_FAMILY_REGISTRY,
    SENSOR_MODEL_OPTIONS,
    INJECTABLE_TIP_SENSOR_FAMILIES,
    TIP_MATERIAL_PROFILE_BY_FAMILY,
)
from robot_grasp.robotics.sensing.factory import build_sensor_processor
from robot_grasp.robotics.sensing.presets import sensor_preset_for_model


@pytest.mark.parametrize("family", list(SENSOR_FAMILY_REGISTRY.keys()))
class TestSensorFamilyOnboardingCompleteness:

    def test_family_in_model_options(self, family):
        assert family in SENSOR_MODEL_OPTIONS

    def test_family_has_injectable_tip_entry(self, family):
        assert family in INJECTABLE_TIP_SENSOR_FAMILIES

    def test_family_has_material_profile_mapping(self, family):
        assert family in TIP_MATERIAL_PROFILE_BY_FAMILY

    def test_family_has_working_preset(self, family):
        preset = sensor_preset_for_model(family)
        assert isinstance(preset, dict)
        assert preset.get("model") == family

    def test_family_has_working_factory_route(self, family, tmp_path):
        data_dir = tmp_path / "sensor_models"
        data_dir.mkdir(parents=True)
        processor, cfg, ctx = build_sensor_processor(
            sensor_name="test",
            config_value=family,
            data_dir=str(data_dir),
            saturate_limits=True,
            strict_mode=False,
        )
        assert processor is not None
        assert cfg.get("model") == family

    def test_family_sensor_has_protocol_properties(self, family, tmp_path):
        data_dir = tmp_path / "sensor_models"
        data_dir.mkdir(parents=True)
        processor, _, _ = build_sensor_processor(
            sensor_name="test",
            config_value=family,
            data_dir=str(data_dir),
            saturate_limits=True,
            strict_mode=False,
        )
        assert hasattr(processor, "has_inverse")
        assert hasattr(processor, "family")
        assert hasattr(processor, "signal_dim")
        assert processor.family == family
```

### Task 4: Update sensor-modeling.md onboarding workflow — P2

Update the "Adding a New Family" section to reflect the new registry pattern:

```markdown
## Adding a New Family (Updated Workflow)

1. Add family entry to `SENSOR_FAMILY_REGISTRY` in `defaults.py`.
2. Add constants and material profile mapping in `defaults.py`.
3. Add tip template support in `tip_xml_library.py` (family extra sites).
4. Implement processor class in `models.py` satisfying `SensorProtocol`.
5. Add builder function in `factory.py` `_FAMILY_BUILDERS`.
6. Add preset support in `presets.py`.
7. Run `test_sensor_onboarding_completeness.py` to verify all integration points.
8. Add calibration artifact/report contract.
```

### Task 5: Full validation sweep — P0

Run all sensor-related tests to verify the complete prompt pack has left no regressions:

```bash
python -m pytest \
    src/tests/test_sensor_physics_models.py \
    src/tests/test_sensor_presets.py \
    src/tests/test_sensor_channel_bounds.py \
    src/tests/test_sensor_sign_inference.py \
    src/tests/test_sensor_global_toggles.py \
    src/tests/test_sensor_onboarding_completeness.py \
    src/tests/test_ui_sensor_override_updates.py \
    src/tests/test_optimization_family_selector.py \
    -q
```

Also run the control safety checks:
```bash
python -m pytest \
    src/tests/test_mpc_controller.py \
    src/tests/test_pid_controller.py \
    src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
    -q
```

## Constraints

- Registry-driven routing must produce identical sensor processors for all existing families.
- Multi-channel observation keys must not break existing observation consumers (additive only).
- The onboarding test must pass for ALL currently registered families.
- Do not add actual new sensor families in this prompt — only prepare the surface.

## Definition of Done

- [ ] factory.py uses `_FAMILY_BUILDERS` dict for family routing.
- [ ] Builder functions extracted from inline if/elif.
- [ ] `signal_dim` property on all sensor classes.
- [ ] Multi-channel `{name}__signal` observation key for high-dim sensors.
- [ ] `test_sensor_onboarding_completeness.py` runs and passes for P1, N1, A2.
- [ ] sensor-modeling.md updated with registry-based workflow.
- [ ] Full validation sweep passes with zero failures.
- [ ] No behavioral change in any existing pipeline output.

---
type: prompt
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, architecture, registry]
---

# Prompt 4A — Sensor Interface Protocol & Family Registry

## Objective

Formalize the sensor interface as a typed Protocol, replace if/elif routing chains with a
family registry pattern, and clean up dead stubs (`infer_is_electrical_model`, bounds stubs).

## Pre-Reads

1. [shared-context.md](./shared-context.md) — full architecture and file map
2. /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md — findings F5, F14
3. docs/simulator-usage/sensor-modeling.md — "Adding a New Family" workflow

## Scope

Files to edit:
- `src/robot_grasp/robotics/sensing/models.py` (add Protocol)
- `src/robot_grasp/robotics/sensing/factory.py` (add registry, clean stubs)
- `src/robot_grasp/robotics/sensing/defaults.py` (registry data)
- `src/robot_grasp/robotics/sensing/utils.py` (remove or mark dead stubs)
- `src/robot_grasp/robotics/sensing/__init__.py` (update exports)
- `src/tests/test_sensor_physics_models.py` (update inference helper tests)

## Tasks

### Task 1: Define SensorProtocol — P1

**Required implementation in models.py:**
```python
from typing import Protocol, runtime_checkable

@runtime_checkable
class SensorProtocol(Protocol):
    """Contract for all sensor implementations.

    Required methods:
        read: Forward model — raw force → sensor reading.
        infer_force: Inverse model — sensor reading → estimated force.
        signal_vector: Multi-channel signal output (may be empty).
        reset: Reset internal state.

    Properties:
        has_inverse: Whether infer_force provides a meaningful inverse.
        family: Canonical family identifier.
    """

    @property
    def has_inverse(self) -> bool: ...

    @property
    def family(self) -> str: ...

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None): ...
    def infer_force(self, reading): ...
    def signal_vector(self) -> np.ndarray: ...
    def reset(self) -> None: ...
```

Add `has_inverse` and `family` properties to all four sensor classes:
- IdealSensor: `has_inverse=True`, `family="IDEAL"`
- PassiveMechanicalSensor: `has_inverse=True`, `family="P1"`
- AnalyticalPneumaticSensor: `has_inverse=True`, `family="N1"`
- SurrogateSensor: `has_inverse=False`, `family="A2"`

Update BaseSensor to implement default `has_inverse=True` and `family=""`.

### Task 2: Create Family Registry in defaults.py — P1

Replace hardcoded if/elif chains with a declarative registry:

```python
from dataclasses import dataclass
from typing import Type

@dataclass(frozen=True)
class SensorFamilySpec:
    """Declarative sensor family specification."""
    canonical_name: str
    processor_key: str
    category: str  # "passive", "analytical", "surrogate"
    has_inverse: bool
    default_material_profile: str

SENSOR_FAMILY_REGISTRY: dict[str, SensorFamilySpec] = {
    "P1": SensorFamilySpec("P1", "passive", "passive", True, TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL),
    "N1": SensorFamilySpec("N1", "analytical", "analytical", True, TIP_MATERIAL_PROFILE_FORCE_TRACKING),
    "A2": SensorFamilySpec("A2", "surrogate", "surrogate", False, TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC),
}
```

Then derive the existing set constants from this registry:
```python
PASSIVE_SENSOR_FAMILIES = {k for k, v in SENSOR_FAMILY_REGISTRY.items() if v.category == "passive"}
ANALYTICAL_SENSOR_FAMILIES = {k for k, v in SENSOR_FAMILY_REGISTRY.items() if v.category == "analytical"}
SURROGATE_SENSOR_FAMILIES = {k for k, v in SENSOR_FAMILY_REGISTRY.items() if v.category == "surrogate"}
MODELED_SENSOR_FAMILIES = set(SENSOR_FAMILY_REGISTRY.keys())
_PROCESSOR_BY_IMPLEMENTED_MODEL = {k: v.processor_key for k, v in SENSOR_FAMILY_REGISTRY.items()}
```

This allows future families to be added by inserting one registry entry.

### Task 3: Clean up dead stubs — P2

1. **`infer_is_electrical_model()`** in factory.py: Keep the function but add a clear docstring:
   ```python
   def infer_is_electrical_model(model_name: str) -> bool:
       """Placeholder for future AC/electrical family classification. Currently always False."""
       _ = model_name
       return False
   ```

2. **`sensor_measurement_bounds()`** and **`sensor_force_bounds()`** in utils.py:
   These always return None. Either:
   - (a) Remove them entirely and remove from `__init__.py` exports, OR
   - (b) Mark with `# TODO: implement when per-family measurement bounds are needed` and keep.

   Prefer option (a) if no code calls them outside tests. Search for callers first.

### Task 4: Update __init__.py exports — P2

Add `SensorProtocol` and `SensorFamilySpec` to `__init__.py` exports.
Remove any cleaned-up stubs from exports.

## Validation

### New Tests

1. **test_all_sensor_classes_satisfy_protocol:**
   - Assert `isinstance(IdealSensor(), SensorProtocol)` is True for all four classes.

2. **test_family_registry_consistent_with_set_constants:**
   - Assert `PASSIVE_SENSOR_FAMILIES == {"P1"}` (derived from registry).
   - Assert `MODELED_SENSOR_FAMILIES == {"P1", "N1", "A2"}`.
   - Assert all registry entries have non-empty `canonical_name` and `processor_key`.

3. **test_sensor_has_inverse_property:**
   - Assert `SurrogateSensor(...).has_inverse is False`.
   - Assert `AnalyticalPneumaticSensor(...).has_inverse is True`.

### Regression
```bash
python -m pytest src/tests/test_sensor_physics_models.py src/tests/test_sensor_presets.py src/tests/test_sensor_global_toggles.py -q
```

## Constraints

- The registry is additive — do not change the VALUES of existing constants.
- Ensure that SENSOR_MODEL_OPTIONS tuple order is preserved for UI dropdown compatibility.
- Do not refactor factory.py routing to use the registry yet — that is prompt 6A scope.
- The Protocol is for documentation and `isinstance()` checks only. Do not enforce Protocol
  subclassing on existing classes (they satisfy it structurally).

## Definition of Done

- [ ] `SensorProtocol` defined with `has_inverse`, `family`, `read`, `infer_force`, `signal_vector`, `reset`.
- [ ] All four sensor classes satisfy `SensorProtocol` (runtime_checkable passes).
- [ ] `SensorFamilyRegistry` drives existing set constants.
- [ ] Dead stubs cleaned or documented.
- [ ] __init__.py exports updated.
- [ ] Three new tests pass; all existing tests pass.

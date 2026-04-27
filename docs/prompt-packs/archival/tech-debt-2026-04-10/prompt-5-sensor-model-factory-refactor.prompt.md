---
type: prompt
status: active
updated: 2026-04-10
tags: [tech-debt, sensor, factory, registry, deduplication]
depends-on: [prompt-1-shared-state-decomposition]
---

# Prompt 5 -- Sensor Model and Factory Refactor

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/robotics/sensing/models.py` (full file -- 663 lines, focus on
> `_clip_force`/`_clip_voltage`/`_clip_scalar_output` methods in each family),
> `src/robot_grasp/robotics/sensing/factory.py` (full file -- 457 lines, focus on
> `build_sensor_processor` if-elif chain and `SensorProcessorCache._make_key`),
> `src/robot_grasp/robotics/sensing/defaults.py` (sensor family defaults).

## Objective

Unify duplicated clipping logic across sensor families into the `BaseSensor` ABC,
convert the 246-line if-elif factory into a registry-based dispatcher, and fix
the fragile cache key construction.

## Background

Four sensor families (`IdealSensor`, `PassiveMechanicalSensor`,
`AnalyticalPneumaticSensor`, `SurrogateSensor`) each implement their own
`_clip_force`/`_clip_voltage`/`_clip_scalar_output` method with identical
semantics: check `saturate_limits` flag, then clamp to optional min/max bounds.
`IdealSensor` uses array ops (`np.maximum/minimum`) while the others use scalar
`max/min`. The factory function dispatches on model name through a 246-line
if-elif chain. The cache key uses `str()` coercion, making configs with
`{"dim": 32}` and `{"dim": "32"}` collide.

## What to Implement

### 1. Unify clipping in `BaseSensor`

Add a clipping method to the base class that handles both scalar and array inputs:

```python
class BaseSensor(ABC):
    def _clip_output(
        self,
        value: float | np.ndarray,
        low: float | None,
        high: float | None,
    ) -> float | np.ndarray:
        """Clamp value to [low, high] if saturation limits are enabled."""
        if not self.saturate_limits:
            return value
        if isinstance(value, np.ndarray):
            if low is not None:
                value = np.maximum(value, low)
            if high is not None:
                value = np.minimum(value, high)
        else:
            if low is not None:
                value = max(low, value)
            if high is not None:
                value = min(high, value)
        return value
```

Update each family to call `self._clip_output(value, self.force_min, self.force_max)`
instead of their own `_clip_force`/`_clip_voltage`/`_clip_scalar_output`.

### 2. Make `BaseSensor.reset()` defensive

Add a log warning for subclasses that don't override `reset()`:

```python
class BaseSensor(ABC):
    def reset(self) -> None:
        """Reset internal state. Subclasses SHOULD override if they have state."""
        # Base implementation is intentionally empty for stateless sensors.
        pass
```

The stateless `IdealSensor` is fine with the default. For stateful families
(P1, N1, A2), verify they already override `reset()`.

### 3. Convert factory to registry pattern

Replace the if-elif chain in `build_sensor_processor` with a registry:

```python
from typing import Protocol

class SensorBuilder(Protocol):
    def __call__(
        self,
        config: dict,
        strict: bool,
    ) -> BaseSensor: ...

_SENSOR_BUILDERS: dict[str, SensorBuilder] = {}

def register_sensor_builder(families: set[str]) -> Callable:
    """Decorator to register a builder for a set of sensor family names."""
    def decorator(fn: SensorBuilder) -> SensorBuilder:
        for fam in families:
            _SENSOR_BUILDERS[fam.upper()] = fn
        return fn
    return decorator

@register_sensor_builder({"P1", "PASSIVE_MECHANICAL"})
def _build_passive(config: dict, strict: bool) -> PassiveMechanicalSensor:
    # ... extract sub-config, validate, construct

@register_sensor_builder({"N1", "ANALYTICAL_PNEUMATIC"})
def _build_analytical(config: dict, strict: bool) -> AnalyticalPneumaticSensor:
    # ...

@register_sensor_builder({"A2", "SURROGATE"})
def _build_surrogate(config: dict, strict: bool) -> SurrogateSensor:
    # ...

def build_sensor_processor(requested_model: str, config: dict, strict: bool = False) -> BaseSensor:
    model_key = requested_model.upper()
    if model_key in _IDEAL_FAMILIES:
        return IdealSensor(...)
    builder = _SENSOR_BUILDERS.get(model_key)
    if builder is None:
        if strict:
            raise SensorModelResolutionError(f"Unknown sensor model: {requested_model}")
        log_event("sensor_unknown_model_fallback", model=requested_model)
        return IdealSensor(...)
    return builder(config, strict)
```

### 4. Fix `SensorProcessorCache._make_key`

Replace the string-coercion key with a deterministic structural hash:

```python
import hashlib
import json

def _make_key(self, config_value: Mapping) -> str:
    """Create a deterministic cache key from config structure."""
    canonical = json.dumps(
        self._canonicalize(config_value),
        sort_keys=True,
        default=str,  # fallback for non-JSON types
    )
    return hashlib.md5(canonical.encode()).hexdigest()

def _canonicalize(self, obj: object) -> object:
    if isinstance(obj, Mapping):
        return {str(k): self._canonicalize(v) for k, v in sorted(obj.items())}
    if isinstance(obj, (list, tuple)):
        return [self._canonicalize(v) for v in obj]
    return obj
```

This preserves type information (32 vs "32") and handles nested dicts correctly.

### 5. Standardize strict-mode validation across all families

Ensure that strict mode validates constructor inputs for ALL families, not just
surrogate and unknown models. For passive/analytical families, add:

```python
if strict:
    if young_modulus <= 0:
        raise SensorModelResolutionError(f"Invalid Young's modulus: {young_modulus}")
    if damping_coefficient < 0:
        raise SensorModelResolutionError(f"Invalid damping: {damping_coefficient}")
```

### 6. Document `AnalyticalPneumaticSensor.infer_force` discriminant clamping

The `max(0.0, disc)` at line 365 silently absorbs impossible voltage readings.
Add a log_event warning when the discriminant is negative:

```python
if disc < 0:
    log_event("n1_negative_discriminant", voltage=voltage, disc=disc, level="DEBUG")
    disc = 0.0
```

### 7. Name magic numbers in `SurrogateSensor._forward_signal` fallback

Replace the bare `0.9, 1.3, 2.2, 0.5, 0.37` coefficients with named constants
and add a docstring explaining their origin:

```python
# Deterministic fallback signal coefficients (empirically tuned to match
# typical A2 output range when NPZ artifact is unavailable)
_FALLBACK_PHASE_1 = 0.9
_FALLBACK_AMPLITUDE_1 = 1.3
# ...
```

## Tests

Modify existing tests:

```python
# In test_sensor_physics_models.py
def test_base_clip_output_scalar():
    sensor = IdealSensor(saturate_limits=True, force_min=-5.0, force_max=5.0)
    assert sensor._clip_output(10.0, -5.0, 5.0) == 5.0

def test_base_clip_output_array():
    sensor = IdealSensor(saturate_limits=True, force_min=-5.0, force_max=5.0)
    result = sensor._clip_output(np.array([10.0, -10.0]), -5.0, 5.0)
    np.testing.assert_array_equal(result, [5.0, -5.0])

def test_cache_key_type_preserving():
    """Config with int 32 and string '32' produce different cache keys."""
    cache = SensorProcessorCache()
    key_int = cache._make_key({"dim": 32})
    key_str = cache._make_key({"dim": "32"})
    assert key_int != key_str
```

## Verification

```bash
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py src/tests/test_sensor_calibration.py -q
python -m pytest src/tests/test_layer_constraints.py -q
```

## Checkpoint Summary

- [ ] `BaseSensor._clip_output` implemented; 4 family-specific clip methods replaced
- [ ] Factory converted to decorator-based registry
- [ ] 246-line if-elif chain eliminated
- [ ] `SensorProcessorCache._make_key` uses JSON canonical hash
- [ ] Strict-mode validation covers all sensor families
- [ ] N1 negative discriminant logged
- [ ] SurrogateSensor fallback coefficients named and documented
- [ ] All existing sensor tests pass
- [ ] New tests for clipping and cache key pass

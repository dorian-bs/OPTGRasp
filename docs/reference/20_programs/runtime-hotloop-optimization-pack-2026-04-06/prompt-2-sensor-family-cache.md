---
type: prompt
status: active
created: 2026-04-06
tags: [performance, caching, sensor, pathlib]
hotspot: H2+H3
estimated-savings: "6s (80% of hotspot)"
risk: none
behavior-change: false
---

# Prompt 2 — Cache Sensor Family Classification

## Context

Read [shared-context.md](shared-context.md) and `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` first.

## Problem

Three functions form a call chain that dominates Python-side overhead:

1. `sensor_model_stem()` (defaults.py:401) — creates a `pathlib.Path` object to extract
   the stem from a sensor model name string. Called **521,828 times** (2.56s).
2. `infer_sensor_family()` (defaults.py:410) — calls `sensor_model_stem()` then does
   string splitting. Called **521,788 times** (2.87s).
3. `_sensor_family()` (pinch_task.py:254) — calls `infer_sensor_family()` after a dict
   lookup. Called **379,471 times** (2.29s).

Downstream callers `_is_modeled_soft_touch_sensor()` (237K calls, 1.40s) and
`_is_n1_soft_touch_sensor()` (119K calls, 0.76s) each chain through `_sensor_family()`.

The sensor model name for a given sensor **never changes within a scenario**. The sensor
configs are set at init and only refreshed on reset. All this work is redundant.

## Required Changes

### Layer 1: Add lru_cache to `sensor_model_stem` and `infer_sensor_family`

In `defaults.py`, these are module-level pure functions with string input. Add
`@functools.lru_cache(maxsize=64)`:

```python
@functools.lru_cache(maxsize=64)
def sensor_model_stem(model_name: str) -> str:
    ...

@functools.lru_cache(maxsize=64)
def infer_sensor_family(model_name: str) -> str:
    ...
```

This eliminates pathlib overhead for repeated calls with the same model name.
The cache persists across scenarios (model name → family is a global invariant).

Import `functools` at the top of the file if not already imported.

### Layer 2: Add per-scenario classification cache to PinchTaskEnv

In `pinch_task.py`, add a method that pre-computes sensor classification dicts
after sensor configs are loaded:

```python
def _build_sensor_classification_cache(self):
    """Pre-compute sensor family and soft-touch classification. Call after sensor_configs set."""
    self._family_cache = {}
    self._is_soft_touch_cache = {}
    self._is_n1_cache = {}
    for name in self.sensor_configs:
        family = self._sensor_family(name)
        self._family_cache[name] = family
        self._is_soft_touch_cache[name] = (
            str(name) in self._soft_touch_sensor_names
            and family in {"P1", "N1", "A2"}
        )
        self._is_n1_cache[name] = (
            family == "N1"
            and str(name) in self._soft_touch_sensor_names
        )
```

Then replace the hot-path methods to use the cache:

```python
def _sensor_family(self, sensor_name: str) -> str:
    cached = getattr(self, "_family_cache", None)
    if cached is not None and sensor_name in cached:
        return cached[sensor_name]
    # Fallback to live computation
    cfg = self.sensor_configs.get(str(sensor_name), {})
    model_name = (
        cfg.get("model", sensor_defaults.DEFAULT_SENSOR_MODEL)
        if isinstance(cfg, dict)
        else sensor_defaults.DEFAULT_SENSOR_MODEL
    )
    return sensor_defaults.infer_sensor_family(model_name)

def _is_modeled_soft_touch_sensor(self, sensor_name: str) -> bool:
    cached = getattr(self, "_is_soft_touch_cache", None)
    if cached is not None and sensor_name in cached:
        return cached[sensor_name]
    family = self._sensor_family(sensor_name)
    return str(sensor_name) in self._soft_touch_sensor_names and family in {"P1", "N1", "A2"}

def _is_n1_soft_touch_sensor(self, sensor_name: str) -> bool:
    cached = getattr(self, "_is_n1_cache", None)
    if cached is not None and sensor_name in cached:
        return cached[sensor_name]
    return (
        self._sensor_family(sensor_name) == "N1"
        and str(sensor_name) in self._soft_touch_sensor_names
    )
```

### Layer 3: Call the cache builder at init and reset

Find where `self.sensor_configs` is set (likely in `__init__` or `reset()`).
Add `self._build_sensor_classification_cache()` after sensor configs are finalized.

The cache is automatically invalidated because `reset()` reconstructs the
PinchTaskEnv or re-sets sensor_configs.

## Files to Edit

- `src/robot_grasp/robotics/sensing/defaults.py` — add `@lru_cache` to two functions
- `src/robot_grasp/simulator/pinch_task.py` — add classification cache + use it

## Validation

```bash
python -m pytest src/tests/test_defaults_modules.py \
  src/tests/test_optimization_family_selector.py \
  src/tests/test_contact_prefilter_fast_obs.py \
  src/tests/test_sensor_physics_models.py -q
```

Verify `infer_sensor_family` still returns correct values by running:
```python
from robot_grasp.robotics.sensing.defaults import infer_sensor_family
assert infer_sensor_family("sensor_N1_left") == "N1"
assert infer_sensor_family("ideal") == "IDEAL"
assert infer_sensor_family("sensor_A2_full_1000") == "A2"
```

## Done When

- [ ] `sensor_model_stem` and `infer_sensor_family` have `@lru_cache`
- [ ] PinchTaskEnv has `_family_cache`, `_is_soft_touch_cache`, `_is_n1_cache` dicts
- [ ] Hot-path methods use cache with fallback to live computation
- [ ] Cache is built after sensor configs are set (init and reset)
- [ ] All existing tests pass
- [ ] No behavioral change — same family string returned for each sensor name

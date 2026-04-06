---
type: prompt
status: active
created: 2026-04-06
tags: [performance, caching, sensor, mixin]
hotspot: H4
estimated-savings: "1.2s (50% of hotspot)"
risk: low
behavior-change: false
---

# Prompt 3 — Cache Channel Classification in Sensor Mixin

## Context

Read [shared-context.md](shared-context.md) and `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` first.

## Problem

Two methods in `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` classify channels
by sensor family on every call. They are called on every observation cycle:

1. `_channel_uses_surrogate_family()` (line 41) — **47,432 calls**, 0.37s cumulative.
   Builds a dict from `active_sensor_config`, calls `infer_sensor_family`, checks set
   membership. All work is redundant within a scenario because `active_sensor_config`
   does not change between resets.

2. `_is_complex_force_location_channel()` (line 298) — **94,883 calls**, 0.81s cumulative.
   Same pattern plus calls `processor.signal_vector()` and checks dimensionality.
   The signal_vector dimension is fixed for a given sensor model.

Current code (line 41-49):
```python
def _channel_uses_surrogate_family(self, channel):
    channel_key = str(channel or "")
    if not channel_key:
        return False
    cfg = dict(getattr(self, "active_sensor_config", {}) or {}).get(channel_key, {})
    family = sensor_defaults.infer_sensor_family(str(dict(cfg or {}).get("model", "ideal") or "ideal"))
    return family in set(sensor_defaults.SURROGATE_SENSOR_FAMILIES)
```

Current code (line 298-320):
```python
def _is_complex_force_location_channel(self, channel):
    ch = str(channel or "")
    if not ch:
        return False
    active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
    cfg = active_cfg.get(ch, {}) if isinstance(active_cfg, dict) else {}
    family = sensor_defaults.infer_sensor_family(str(cfg.get("model", "ideal") or "ideal"))
    if family in set(sensor_defaults.SURROGATE_SENSOR_FAMILIES):
        return True
    processor = getattr(getattr(self, "env", None), "sensor_processors", {}).get(ch)
    if processor is None:
        return False
    try:
        sig = np.asarray(processor.signal_vector(), dtype=np.float64).reshape(-1)
        if sig.size > 1:
            return True
    except Exception:
        pass
    return False
```

## Required Changes

### Step 1: Add a channel classification cache builder

Add to the sensor mixin a method that pre-computes classification sets:

```python
def _build_channel_classification_cache(self):
    """Pre-compute surrogate and complex channel sets for the current scenario."""
    surrogate_set = set()
    complex_set = set()
    active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
    for ch_key, cfg in active_cfg.items():
        ch = str(ch_key)
        model_name = str(dict(cfg or {}).get("model", "ideal") or "ideal")
        family = sensor_defaults.infer_sensor_family(model_name)
        if family in sensor_defaults.SURROGATE_SENSOR_FAMILIES:
            surrogate_set.add(ch)
            complex_set.add(ch)
            continue
        processor = getattr(getattr(self, "env", None), "sensor_processors", {}).get(ch)
        if processor is not None:
            try:
                sig = np.asarray(processor.signal_vector(), dtype=np.float64).reshape(-1)
                if sig.size > 1:
                    complex_set.add(ch)
            except Exception:
                pass
    self._surrogate_channels = frozenset(surrogate_set)
    self._complex_channels = frozenset(complex_set)
```

### Step 2: Replace hot-path methods with cache lookups

```python
def _channel_uses_surrogate_family(self, channel):
    ch = str(channel or "")
    if not ch:
        return False
    cached = getattr(self, "_surrogate_channels", None)
    if cached is not None:
        return ch in cached
    # Fallback (pre-cache or no active_sensor_config yet)
    cfg = dict(getattr(self, "active_sensor_config", {}) or {}).get(ch, {})
    family = sensor_defaults.infer_sensor_family(str(dict(cfg or {}).get("model", "ideal") or "ideal"))
    return family in set(sensor_defaults.SURROGATE_SENSOR_FAMILIES)

def _is_complex_force_location_channel(self, channel):
    ch = str(channel or "")
    if not ch:
        return False
    cached = getattr(self, "_complex_channels", None)
    if cached is not None:
        return ch in cached
    # Fallback (pre-cache)
    active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
    cfg = active_cfg.get(ch, {}) if isinstance(active_cfg, dict) else {}
    family = sensor_defaults.infer_sensor_family(str(cfg.get("model", "ideal") or "ideal"))
    if family in set(sensor_defaults.SURROGATE_SENSOR_FAMILIES):
        return True
    processor = getattr(getattr(self, "env", None), "sensor_processors", {}).get(ch)
    if processor is None:
        return False
    try:
        sig = np.asarray(processor.signal_vector(), dtype=np.float64).reshape(-1)
        if sig.size > 1:
            return True
    except Exception:
        pass
    return False
```

### Step 3: Wire the cache builder into scenario init

Find where `active_sensor_config` is set (typically in the env init or reset path of
the physics thread). Call `self._build_channel_classification_cache()` after
`active_sensor_config` is finalized and `env.sensor_processors` are available.

Also invalidate on reset:
```python
self._surrogate_channels = None
self._complex_channels = None
```

## Files to Edit

- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py`
- The file that sets `active_sensor_config` (likely `thread.py` or `pinch_task.py`)

## Validation

```bash
python -m pytest src/tests/test_contact_prefilter_fast_obs.py \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_optimization_family_selector.py -q
```

## Done When

- [ ] `_surrogate_channels` and `_complex_channels` frozensets are cached per scenario
- [ ] `_channel_uses_surrogate_family` uses frozenset lookup with fallback
- [ ] `_is_complex_force_location_channel` uses frozenset lookup with fallback
- [ ] Cache is built after active_sensor_config and sensor_processors are ready
- [ ] Cache is invalidated on reset
- [ ] All existing tests pass

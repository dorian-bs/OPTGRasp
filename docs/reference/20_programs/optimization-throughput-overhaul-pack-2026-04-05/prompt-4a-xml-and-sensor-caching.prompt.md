---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, xml, sensor, caching, reset]
decision: 4A
---

# Prompt 4A — XML Build Caching and Sensor Processor Reuse

## Prompt Text

You are executing OPT optimization throughput overhaul batch 4A.

Objective:
- Cache the XML-derived MjModel across candidate resets when only controller
  parameters change (most candidates).
- Cache sensor processors across resets when sensor configuration is unchanged.
- Separate metadata extraction from XML build so it doesn't re-parse.
- Estimated impact: eliminate ~60-80% of per-candidate reset overhead.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.

Primary scope:
- `src/robot_grasp/config/xml/builder.py` (XML build pipeline)
- `src/robot_grasp/robotics/sensing/factory.py` (sensor processor creation)
- `src/robot_grasp/simulator/pinch_task.py` (reset path, `init_env`)
- `src/robot_grasp/ui/runtime/physics/mixins/env.py` (environment mixin init)

## Problem Analysis

### Current reset path per candidate

Every candidate evaluation triggers:
1. `build_active_xml()` — ElementTree parse → filter bodies/geoms → inject sensors/materials → serialize
2. `mujoco.MjModel.from_xml_string()` — compile MjModel from XML string
3. `mujoco.MjData(model)` — allocate simulation data
4. `build_sensor_processor()` — instantiate sensor model (SurrogateSensor loads neural net from disk)
5. Extract metadata (joint names, contact pairs, etc.) from the model

### Cost breakdown (estimated per-candidate)

| Step | Cost | Changes between candidates? |
|------|------|-----------------------------|
| XML parse + filter + serialize | 1-3ms | Only if tip/material changes |
| MjModel compilation | 2-5ms | Only if XML changes |
| MjData allocation | <1ms | Always (cheap) |
| Sensor processor build | 1-50ms | Only if sensor model name changes |
| Metadata extraction | 0.5-1ms | Only if XML changes |

Typical optimization: 80 candidates × 3 generations/min × 10 solves/candidate.
Most candidates change only controller parameters (kp, ki, kd, horizon, weights).
XML, sensor model, and tip geometry are fixed for the entire optimization run.

### Waste quantification

- 80 candidates × (3ms XML + 3ms MjModel + 10ms sensor) = ~1,280ms per generation
  for work that produces identical results every time.
- Over a 100-generation run: ~128 seconds of pure waste.

## Implementation Plan

### Step 1: XML content caching

Add a content-addressable cache to `build_active_xml()`:

```python
_xml_cache = {}

def build_active_xml(base_path, sensor_config, material_config, tip_config):
    cache_key = (base_path, hash_config(sensor_config), hash_config(material_config),
                 hash_config(tip_config))
    if cache_key in _xml_cache:
        return _xml_cache[cache_key]
    xml_string = _build_active_xml_impl(...)
    _xml_cache[cache_key] = xml_string
    return xml_string
```

Invalidation: Cache is keyed on config inputs. When config changes, a new cache
entry is created. Old entries can be cleared when cache exceeds 3 entries.

### Step 2: MjModel caching via mj_copyModel

MuJoCo supports `mj_copyModel` for reusing compiled models:

```python
class PinchTaskEnv:
    _cached_model = None
    _cached_xml_hash = None

    def init_env(self, xml_string):
        xml_hash = hashlib.md5(xml_string.encode()).hexdigest()
        if xml_hash == self._cached_xml_hash and self._cached_model is not None:
            # Reuse compiled model, just reset data
            self.model = self._cached_model
            self.data = mujoco.MjData(self.model)
            mujoco.mj_resetData(self.model, self.data)
        else:
            self.model = mujoco.MjModel.from_xml_string(xml_string)
            self._cached_model = self.model
            self._cached_xml_hash = xml_hash
            self.data = mujoco.MjData(self.model)
```

**Critical**: MjModel is immutable after compilation. Reusing it across resets
is safe because `mj_resetData` only resets MjData (positions, velocities, contacts).

### Step 3: Sensor processor caching

```python
class SensorProcessorCache:
    def __init__(self):
        self._cache = {}

    def get_or_build(self, model_name, sensor_config) -> SensorProcessor:
        key = (model_name, hash(frozenset(sensor_config.items())))
        if key in self._cache:
            proc = self._cache[key]
            proc.reset()  # clear internal state, keep loaded artifacts
            return proc
        proc = build_sensor_processor(model_name, sensor_config)
        self._cache[key] = proc
        return proc
```

**Important for SurrogateSensor**: The neural network artifact (A2 surrogate model)
is loaded from disk in `__init__`. This is the most expensive sensor init (~10-50ms).
The model weights never change during optimization. Caching eliminates this per-reset
cost entirely.

Each sensor processor must implement a `reset()` method that clears observation
history / filter state without reloading the model artifact.

### Step 4: Metadata extraction separation

Currently, metadata (joint names, actuator names, contact pair indices) is extracted
from the MjModel after every `from_xml_string()` call. When the model is cached,
metadata is also unchanged.

```python
class PinchTaskEnv:
    _cached_metadata = None

    def _extract_metadata(self, model):
        if self._cached_xml_hash == self._prev_metadata_hash:
            return self._cached_metadata
        metadata = {
            "joint_names": [...],
            "actuator_names": [...],
            "contact_pairs": [...],
        }
        self._cached_metadata = metadata
        self._prev_metadata_hash = self._cached_xml_hash
        return metadata
```

### Step 5: Optimization-aware reset fast-path

Create a `reset_for_optimization()` method that skips XML rebuild when possible:

```python
def reset_for_optimization(self, candidate_params):
    """Fast reset for optimization: reuse model if XML config unchanged."""
    if self._can_reuse_model(candidate_params):
        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        self._apply_controller_params(candidate_params)
        return
    # Fall back to full reset
    self.full_reset(candidate_params)
```

## Cache Lifecycle

- XML cache: lives for the duration of the optimization run. Cleared on optimization stop.
- MjModel cache: per-PinchTaskEnv instance. Cleared on tip/material config change.
- Sensor cache: per-worker instance. Cleared on sensor model change.
- All caches are worker-local in parallel optimization — no cross-thread sharing needed.

## Implementation Checklist

1. [ ] Add content-addressable cache to `build_active_xml()` with config-based key.
2. [ ] Add MjModel caching to `PinchTaskEnv.init_env()` with XML hash key.
3. [ ] Add `reset()` methods to all sensor processor classes (clear state, keep artifacts).
4. [ ] Create `SensorProcessorCache` class with `get_or_build()` method.
5. [ ] Wire `SensorProcessorCache` into optimization worker init path.
6. [ ] Separate metadata extraction with caching in `PinchTaskEnv`.
7. [ ] Add `reset_for_optimization()` fast-path to `PinchTaskEnv`.
8. [ ] Wire fast-path into `_apply_candidate_to_runtime()` in optimization.py.
9. [ ] Add cache clearing on optimization stop.
10. [ ] Add structured logging for cache hit/miss events.

## Validation Commands

```bash
# Runtime and reset lifecycle
python -m pytest src/tests/test_runtime_sample_queue.py -q

# Sensor factory and model selection
python -m pytest src/tests/test_optimization_family_selector.py -q

# Controller lifecycle (reset path)
python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Defaults modules (ensure no defaults changed)
python -m pytest src/tests/test_defaults_modules.py -q
```

## Exit Criteria

1. XML is rebuilt only when sensor/material/tip config changes.
2. MjModel is recompiled only when XML content changes (hash comparison).
3. Sensor processors are reused across resets (reset() clears state, keeps artifacts).
4. SurrogateSensor neural network is loaded once per optimization run.
5. Metadata is extracted only when model changes.
6. Cache hit rate >95% in typical optimization run (log and verify).
7. Per-candidate reset time reduced from ~15ms to ~2ms for controller-only changes.
8. All reset lifecycle and sensor tests pass.
9. Simulation results are identical with and without caching (determinism preserved).

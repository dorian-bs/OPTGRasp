---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, observation, contact, fast-path]
decision: 5A
---

# Prompt 5A — Observation Fast-Path and Contact Optimization

## Prompt Text

You are executing OPT optimization throughput overhaul batch 5A.

Objective:
- Add an optimization fast-path to `_get_observations()` that skips unneeded
  sensor processing when only fitness-relevant metrics are required.
- Optimize contact scanning from O(n_contacts × n_sensors) to O(n_contacts) with
  pre-filtering by body ID and result caching across sensors.
- Cache controller params that are read every step from SharedState.
- Estimated impact: 15-30% physics loop cycle time reduction.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.

Primary scope:
- `src/robot_grasp/simulator/pinch_task.py` (`_get_observations`, `_build_contact_context`, `_scan_contact_metrics_for_site`)
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (observation bundle)
- `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py` (param caching)

## Problem Analysis

### Contact scan overhead

`_scan_contact_metrics_for_site(site_name)` iterates ALL contacts in `data.contact`:
```python
for i in range(data.ncon):
    contact = data.contact[i]
    geom1 = model.geom(contact.geom1).name
    geom2 = model.geom(contact.geom2).name
    if site_name_matches(geom1, geom2, site_name):
        # accumulate force, area, slip
```

This is called once per active sensor per step. With 4 sensors and 20 contacts:
4 × 20 = 80 geom name lookups per physics step × 500 Hz = 40,000 lookups/second.

**MuJoCo geom name lookup** (`model.geom(id).name`) involves string operations
that are expensive relative to the numerical work being done.

### Observation pipeline redundancy

`_get_observations()` builds a full observation dict for all active sensors, including:
- Contact context (force, area, penetration depth)
- Sensor-specific processing (noise, filtering, saturation)
- Debug/visualization data

During optimization, only the force observation and contact metrics are needed for
fitness computation. Debug data, visualization, and some sensor-specific outputs
are wasted computation.

### Controller param re-reads

`sync_controller_params()` reads 10+ SharedState attributes every control step,
even when nothing has changed. After Prompt 2A adds versioned snapshots, this is
partially addressed. This prompt adds the complementary optimization-specific caching.

## Implementation Plan

### Step 1: Contact pre-filtering by body ID

Replace string-based geom matching with body ID pre-filtering:

```python
def _get_contacts_by_body(self, data, model):
    """Pre-filter contacts by body ID. Called once per step, result shared across sensors."""
    if self._cached_contacts_step == data.time:
        return self._cached_contacts

    # Build body-to-contacts index
    contacts_by_body = defaultdict(list)
    for i in range(data.ncon):
        c = data.contact[i]
        body1 = model.body(model.geom(c.geom1).bodyid).id
        body2 = model.body(model.geom(c.geom2).bodyid).id
        contact_data = self._extract_contact_data(c, i, data)
        contacts_by_body[body1].append(contact_data)
        contacts_by_body[body2].append(contact_data)

    self._cached_contacts = contacts_by_body
    self._cached_contacts_step = data.time
    return contacts_by_body
```

Then sensor lookup becomes O(1):
```python
def _scan_contact_metrics_for_site(self, site_name, contacts_by_body):
    body_id = self._site_to_body_id[site_name]  # cached mapping
    return contacts_by_body.get(body_id, [])
```

### Step 2: Build site-to-body-ID cache

At model init time, build a mapping from sensor site/geom names to body IDs:

```python
def _build_site_body_map(self, model):
    """Map sensor site names to body IDs. Called once at init, O(1) lookup at runtime."""
    self._site_to_body_id = {}
    for sensor_name in self.active_sensors:
        site_name = self._get_sensor_site(sensor_name)
        geom_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, site_name)
        if geom_id >= 0:
            self._site_to_body_id[site_name] = model.geom_bodyid[geom_id]
```

### Step 3: Optimization observation fast-path

Add a `_get_observations_fast()` method for optimization:

```python
def _get_observations_fast(self, action):
    """Minimal observation path for optimization: force + contact only."""
    contacts = self._get_contacts_by_body(self.data, self.model)
    force_obs = {}
    for sensor_name in self.active_sensors:
        body_id = self._site_to_body_id.get(sensor_name)
        sensor_contacts = contacts.get(body_id, [])
        total_force = sum(c.normal_force for c in sensor_contacts)
        force_obs[sensor_name] = total_force
    return force_obs
```

This skips:
- Full contact context building (penetration depth, area decomposition)
- Sensor model processing (noise injection for ideal sensors during optimization)
- Debug/visualization dict construction
- Filter state updates (not needed for inline fitness accumulation)

**Critical realism constraint**: If sensor model is not "ideal", the full observation
path must be used because sensor processing affects force values that determine
fitness. Only skip sensor processing when `sensor_model == "ideal"` or when the
optimization fidelity profile explicitly allows it.

```python
def _should_use_fast_observations(self):
    return (self.optimization_running
            and self.sensor_model_name == "ideal"
            and self.fidelity_profile in ("balanced", "throughput"))
```

### Step 4: Skip zero-force contact context

When total contact force for a sensor is zero, skip detailed contact context:

```python
if total_force < 1e-9:
    return EMPTY_CONTACT_CONTEXT  # pre-allocated singleton
```

This eliminates contact decomposition for non-contacting sensors (~50-70% of
sensor evaluations during approach phase).

### Step 5: Controller param optimization cache

Add a direct-read cache for the optimization path:

```python
class _OptimizationControlCache:
    """Immutable snapshot of controller params for optimization, bypassing SharedState."""
    __slots__ = ('kp', 'ki', 'kd', 'horizon', 'q_weight', 'r_weight', 'target_force')

    def __init__(self, candidate_params):
        self.kp = candidate_params['kp']
        self.ki = candidate_params['ki']
        ...
```

Applied once per candidate, read by controller without SharedState access.

## Realism Impact

- **Contact pre-filtering**: None — same contacts found, just faster lookup.
- **Fast observations**: Only applied with ideal sensors. Real sensor models always
  use full path. No fitness value change.
- **Zero-force skip**: None — zero force produces identical empty context either way.
- **Param cache**: None — same values, just avoids lock overhead.

## Implementation Checklist

1. [ ] Implement `_get_contacts_by_body()` with per-step caching in `PinchTaskEnv`.
2. [ ] Build `_site_to_body_id` mapping at model init.
3. [ ] Refactor `_scan_contact_metrics_for_site()` to use body-indexed contacts.
4. [ ] Add `_get_observations_fast()` for optimization path.
5. [ ] Add `_should_use_fast_observations()` guard checking sensor model and fidelity.
6. [ ] Add zero-force short-circuit in `_build_contact_context()`.
7. [ ] Pre-allocate `EMPTY_CONTACT_CONTEXT` singleton.
8. [ ] Add `_OptimizationControlCache` for direct controller param injection.
9. [ ] Wire fast observation path into PhysicsThread optimization loop.
10. [ ] Preserve full observation path for UI mode and non-ideal sensors.

## Validation Commands

```bash
# Sensor and force observation
python -m pytest src/tests/test_force_intent_policy.py -q

# Fitness components (must be unchanged for ideal sensor)
python -m pytest src/tests/test_optimization_fitness_components.py -q

# Controller IO
python -m pytest src/tests/test_shared_state_controller_io.py -q

# Runtime profiling
python run/architecture/profile_unified.py \
    --suite scaling \
    --controller MPC \
    --scales 1,8,15 \
    --warmup 0.8 \
    --duration 2.2
```

## Exit Criteria

1. Contact scanning is O(n_contacts) per step, not O(n_contacts × n_sensors).
2. Body ID lookup is O(1) via pre-built mapping.
3. Optimization fast-path skips unnecessary sensor processing for ideal sensors.
4. Zero-force contacts short-circuit to empty context.
5. Controller params are injected directly in optimization path.
6. Full observation path preserved for UI and non-ideal sensors.
7. Force tracking fitness values unchanged (regression test).
8. All sensor and fitness tests pass.

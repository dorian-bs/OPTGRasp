---
type: prompt
status: active
created: 2026-04-06
tags: [performance, caching, actuation, mujoco]
hotspot: H1
estimated-savings: "15s (100% of hotspot)"
risk: none
behavior-change: false
---

# Prompt 1 — Cache Actuator Name Lookups

## Context

Read [shared-context.md](shared-context.md) and `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` first.

## Problem

`_named_joint_offsets()` in `actuation.py:670-676` calls `mujoco.mj_id2name()` for every
actuator index on every physics step. With ~4 actuators and ~23.7K steps, this produces
94.9K C API calls totaling 15.19s cumulative — the single largest hotspot.

The actuator index → name mapping is **immutable within a scenario** (actuators are defined
in XML and never change until the next reset). This is pure wasted work.

```python
# Current code (actuation.py:670-676)
def _named_joint_offsets(self, joint_offsets):
    joint_offset_named = {}
    for idx, delta in joint_offsets.items():
        act_name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
        key = act_name if act_name else f"act_{idx}"
        joint_offset_named[key] = float(delta)
    return joint_offset_named
```

## Required Changes

### 1. Add actuator name cache to actuation mixin

In `actuation.py`, add a private cache dict and a method to populate it:

```python
def _ensure_actuator_name_cache(self):
    """Build {actuator_idx → name} cache from current model. Call on env init/reset."""
    if getattr(self, "_actuator_name_cache", None) is not None:
        return
    model = self.env.model
    cache = {}
    for idx in range(model.nu):
        name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
        cache[idx] = name if name else f"act_{idx}"
    self._actuator_name_cache = cache
```

### 2. Use the cache in `_named_joint_offsets`

Replace the per-step mj_id2name calls with cache lookups:

```python
def _named_joint_offsets(self, joint_offsets):
    self._ensure_actuator_name_cache()
    cache = self._actuator_name_cache
    return {cache.get(idx, f"act_{idx}"): float(delta) for idx, delta in joint_offsets.items()}
```

### 3. Invalidate cache on reset

Find where the environment is recreated or reset. Look for:
- `_post_env_reset_updates()` in `env.py`
- `_create_env_instance()` in `env.py`
- `init_env()` in `bootstrap.py`

Add `self._actuator_name_cache = None` in the reset/recreate path so the
cache is rebuilt on next access.

### 4. Also populate the cache eagerly in `_detect_actuator_layout`

`_detect_actuator_layout()` (actuation.py:78) already iterates actuators at init time.
Add a call to `self._ensure_actuator_name_cache()` there so the cache is warm
before the first loop iteration.

## Files to Edit

- `src/robot_grasp/ui/runtime/physics/mixins/actuation.py` — add cache, modify `_named_joint_offsets`
- `src/robot_grasp/ui/runtime/physics/mixins/env.py` — invalidate cache on reset

## Validation

```bash
python -m pytest src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_defaults_modules.py -q
```

## Done When

- [ ] `_named_joint_offsets` does zero `mj_id2name` calls during steady-state loop
- [ ] Cache is invalidated on environment reset/recreation
- [ ] All existing tests pass
- [ ] No behavioral change — returned dict has identical keys and values

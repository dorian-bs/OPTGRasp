---
type: prompt
status: active
created: 2026-04-06
tags: [performance, dirty-flag, control]
hotspot: H6
estimated-savings: "0.5s (90% of hotspot)"
risk: low
behavior-change: false
---

# Prompt 4 — Config Sync Dirty Flag for ForceIntentPolicy

## Context

Read [shared-context.md](shared-context.md) and `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` first.

## Problem

`ForceIntentPolicy.sync_config_from()` (force_intent.py:128) is called **23,715 times**
(once per physics loop). Each call iterates `FORCE_INTENT_CONFIG_FIELDS` (18 fields),
calling `getattr()` on both source and config, plus `_coerce_config_value()` for each
field. This generates **606K** `_coerce_config_value` calls (0.50s cumulative).

In practice, these config fields change only when the user modifies a slider or when
a new scenario starts — never at physics-loop frequency. The sync is redundant 99.9%
of iterations.

Current code (force_intent.py:128-136):
```python
def sync_config_from(self, source, fields: tuple[str, ...] | None = None):
    cfg = self.config
    field_names = FORCE_INTENT_CONFIG_FIELDS if fields is None else tuple(fields)
    for field in field_names:
        if not hasattr(source, field):
            continue
        current = getattr(cfg, field)
        value = getattr(source, field)
        setattr(cfg, field, self._coerce_config_value(current, value))
```

## Required Changes

### Step 1: Add a source-hash helper

Add a method that computes a lightweight hash of the source field values:

```python
def _source_config_hash(self, source, field_names: tuple[str, ...]) -> int:
    """Hash of source field values for dirty-flag comparison."""
    values = []
    for field in field_names:
        if hasattr(source, field):
            values.append((field, getattr(source, field)))
    return hash(tuple(values))
```

Add an instance attribute for the last hash:

```python
def __init__(self, config=None):
    self.config = config if config is not None else ForceIntentPolicyConfig()
    self._last_source_hash: int | None = None
```

### Step 2: Short-circuit sync_config_from when unchanged

```python
def sync_config_from(self, source, fields: tuple[str, ...] | None = None):
    cfg = self.config
    field_names = FORCE_INTENT_CONFIG_FIELDS if fields is None else tuple(fields)

    source_hash = self._source_config_hash(source, field_names)
    if source_hash == self._last_source_hash:
        return
    self._last_source_hash = source_hash

    for field in field_names:
        if not hasattr(source, field):
            continue
        current = getattr(cfg, field)
        value = getattr(source, field)
        setattr(cfg, field, self._coerce_config_value(current, value))
```

### Step 3: Invalidate on reset or scenario change

In `__init__`, `_last_source_hash` is already `None`, which forces the first sync
to run. If `ForceIntentPolicy` is reconstructed on reset, no additional change is
needed. If it persists across scenarios, ensure the hash is cleared:

```python
self._last_source_hash = None
```

### Safety Note

The hash comparison uses Python's `hash()` on a tuple of (field_name, value) pairs.
For float values that are `NaN`, `hash(float('nan'))` is deterministic in CPython.
If a field value is a mutable object, the hash may not catch mutations — but all
FORCE_INTENT_CONFIG_FIELDS are scalar (bool/int/float/str). This is safe.

## Files to Edit

- `src/robot_grasp/robotics/control/force_intent.py`

## Validation

```bash
python -m pytest src/tests/test_force_intent_policy.py \
  src/tests/test_pid_controller.py \
  src/tests/test_mpc_controller.py -q
```

## Done When

- [ ] `sync_config_from` uses a hash-based dirty flag to skip redundant syncs
- [ ] First call always runs (hash is `None`)
- [ ] Hash covers only the field_names tuple being synced
- [ ] All existing force_intent and controller tests pass
- [ ] No behavioral change — same config values for same source state

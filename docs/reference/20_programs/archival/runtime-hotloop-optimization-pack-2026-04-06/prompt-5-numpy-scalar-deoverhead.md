---
type: prompt
status: active
created: 2026-04-06
tags: [performance, numpy, scalar, micro-optimization]
hotspot: H7+H8
estimated-savings: "1.5s (40% of hotspot)"
risk: low
behavior-change: false
---

# Prompt 5 — Replace Scalar NumPy with Python Builtins

## Context

Read [shared-context.md](shared-context.md) and `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` first.

## Problem

The hot loop makes heavy use of NumPy functions on scalar values. NumPy has
significant per-call overhead for scalar operations due to type dispatch, array
creation, and ufunc machinery:

- `np.clip()` — **593,196 calls**, 1.59s cumulative. Used to clamp scalar floats.
- `np._wrapfunc()` — **641,094 calls**, 1.44s (internal NumPy dispatch overhead).
- `np._wrapit()` — **640,966 calls**, 1.12s (more internal dispatch).  
- `np.mean()` — **94,883 calls**, 0.44s. Used on small arrays (2-4 elements).
- `np.sqrt()` on scalars — called within the sensor noise dt-scaling path.

Python builtins `max(lo, min(hi, x))` are 5-10x faster than `np.clip(x, lo, hi)`
for scalar arguments. Similarly, `sum(lst)/len(lst)` beats `np.mean()` for short lists.

**Primary locations** (from flamegraph folded stacks):

1. **sensor.py** (sensor mixin): Lines using `np.clip` on noise-scaled scalars:
   - `_compute_sensor_noise_dt_scaling()` — `np.clip(sample_dt, ...)`, `np.sqrt(...)`
   - `_apply_sensor_measurement_noise()` — multiple `np.clip` on noise output
   - `_apply_robust_lpf_force_filter()` — `np.clip` on filter coefficients

2. **force_intent.py**: Lines using scalar comparisons with np functions:
   - Scattered `np.clip` on force limits, ramp rates, etc.

3. **loop.py**: `_append_plot_and_debug()` — `np.isfinite()` on scalars (use
   `math.isfinite()` instead)

## Required Changes

### Rule: Only replace when argument is provably scalar

Do NOT replace `np.clip` on array arguments. Only replace when:
- The argument is a Python `float` or `int` literal
- The argument was already cast with `float()` or came from `getattr(..., ..., 0.0)`
- The argument is known scalar from upstream type context

### Step 1: Replace scalar np.clip with max/min

Search for patterns like:
```python
np.clip(x, lo, hi)
```
where `x`, `lo`, `hi` are scalar. Replace with:
```python
max(lo, min(hi, x))
```

Or if only upper or lower bound:
```python
min(hi, x)    # for np.clip(x, None, hi)
max(lo, x)    # for np.clip(x, lo, None)
```

### Step 2: Replace scalar np.sqrt with math.sqrt

In files that use `np.sqrt()` on a single float:
```python
import math
# Replace: np.sqrt(max(1e-9, dt_ratio))
# With:    math.sqrt(max(1e-9, dt_ratio))
```

### Step 3: Replace np.isfinite on scalars with math.isfinite

In loop.py `_append_plot_and_debug`:
```python
# Replace: np.isfinite(est_x) and np.isfinite(est_y)
# With:    math.isfinite(est_x) and math.isfinite(est_y)
```

### Step 4: Replace small-array np.mean with sum/len

Where `np.mean()` is called on a Python list of 2-6 elements:
```python
# Replace: float(np.mean(np.asarray(lengths, dtype=np.float64)))
# With:    float(sum(lengths) / len(lengths)) if lengths else 0.0
```

Only do this when the list is small and known-scalar-float. Keep `np.mean()` for
large arrays or when dtype precision matters.

### Step 5: Add `import math` where needed

Add `import math` to files that don't already import it.

## Files to Edit

- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py`
- `src/robot_grasp/robotics/control/force_intent.py`
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py`

## Validation

```bash
python -m pytest src/tests/test_force_intent_policy.py \
  src/tests/test_pid_controller.py \
  src/tests/test_mpc_controller.py \
  src/tests/test_contact_prefilter_fast_obs.py \
  src/tests/test_sensor_physics_models.py -q
```

## Done When

- [ ] All scalar `np.clip` calls in sensor, force_intent, and loop are replaced with `max/min`
- [ ] Scalar `np.sqrt` replaced with `math.sqrt`
- [ ] Scalar `np.isfinite` replaced with `math.isfinite`
- [ ] Small-list `np.mean` replaced with `sum/len` where safe
- [ ] Array-argument NumPy calls are NOT changed
- [ ] `import math` added where used
- [ ] All existing tests pass
- [ ] No numerical difference — verify with `assert abs(old - new) < 1e-12` manually

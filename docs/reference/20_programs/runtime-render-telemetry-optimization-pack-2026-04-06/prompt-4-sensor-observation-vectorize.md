# Prompt 4 — Sensor Observation Vectorize

## Priority: P2 | Risk: Low | Target: 4.6% stage share

## Context

Read the shared context first:
- `docs/reference/20_programs/runtime-render-telemetry-optimization-pack-2026-04-06/shared-context.md`

## Problem

`_compute_force_observation()` is called 2496 times in a 10-second session
(0.103 s own time, 0.04 ms/call) and contributes 4.6% of loop time. The
function constructs per-channel Python dicts for each tactile element on
every call. Most of the cost is Python dict overhead, not MuJoCo data reads.

cProfile line:
```
_compute_force_observation   0.103s  2496 calls  0.041ms/call
```

## Objective

Reduce per-call overhead by pre-allocating output arrays at reset time and
writing directly into them, avoiding dict construction on every tick.

## Implementation

Target file: `src/robot_grasp/robotics/sensors/fingertip_sensor.py`
(or the specific sensor file containing `_compute_force_observation`)

1. At `reset()` / `init()`, pre-allocate a flat numpy array sized to
   the number of tactile channels × 3 (xyz force components):
   ```python
   self._obs_buffer = np.zeros((n_channels, 3), dtype=np.float64)
   ```
2. In `_compute_force_observation()`, write into the pre-allocated buffer
   instead of building a new dict:
   ```python
   np.copyto(self._obs_buffer[i], force_vec)
   ```
3. Return a view or the buffer reference. Consumers that need a dict can
   convert lazily.
4. If consumers REQUIRE dict format, keep the dict construction but cache
   the key list to avoid repeated string allocation:
   ```python
   # At init
   self._channel_keys = [f"channel_{i}" for i in range(n_channels)]
   # At observe
   return dict(zip(self._channel_keys, self._obs_buffer))
   ```

## Constraints

- Observation semantics must not change — downstream consumers must receive
  identical force values.
- If the sensor count changes at runtime (it shouldn't), the buffer must be
  resized.
- Thread safety: observation is computed on the physics thread only, so no
  lock needed for the buffer.
- Do not change the public API signature of `observe()` / `get_observation()`.

## Expected Impact

Dict construction overhead drops by ~60%. Stage share from 4.6% to ~2%.
0.04 ms/call → ~0.016 ms/call.

## Validation

```bash
python -m pytest src/tests/test_contact_prefilter_fast_obs.py src/tests/test_force_intent_policy.py -q
python run/architecture/profile_unified.py --suite headless --duration 10 --warmup 3
```

Verify: `observe` stage timing decreases, force values are numerically
identical to baseline.

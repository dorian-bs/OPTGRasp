---
type: prompt
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, correctness]
---

# Prompt 1A — Surrogate Inverse Model & Sensor Model Correctness

## Objective

Fix three correctness issues in the sensor model layer that affect force inference accuracy and control-loop feedback quality.

## Pre-Reads

1. [shared-context.md](./shared-context.md) — full architecture and file map
2. /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md — findings F1, F2, F3

## Scope

Files to edit:
- `src/robot_grasp/robotics/sensing/models.py`
- `src/robot_grasp/robotics/sensing/defaults.py` (add new defaults if needed)
- `src/tests/test_sensor_physics_models.py` (add regression tests)

Files to read but NOT edit:
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (understand current workaround)
- `src/robot_grasp/robotics/sensing/factory.py` (understand construction)

## Tasks

### Task 1: Fix SurrogateSensor.infer_force() — P0

**Problem:** `infer_force(self, reading)` ignores `reading` and returns `self._last_force_n`.
This means any caller that passes a noisy/modified ADC reading gets back the exact ideal force
from the last `read()` call, defeating the purpose of the inverse model.

**Current workaround:** The sensor mixin uses `_surrogate_force_from_noisy_reading()` which does a
ratio-proxy: `force = ideal_force * (noisy_reading / clean_reading)`. This is fragile and bounded
to [-3.0, 3.0] clip ratio.

**Required fix:**
1. Add a `_has_inverse` property to `BaseSensor` (default `True`). Set it to `False` on `SurrogateSensor`.
2. In `SurrogateSensor.infer_force()`, implement a scaled-ratio inverse when no learned inverse exists:
   - If `abs(self._last_signal_scalar) > 1e-9`: `force = self._last_force_n * (reading / self._last_signal_scalar)`
   - Else: return `self._last_force_n`
   - Store `self._last_signal_scalar` from the scalarized output of the last `read()` call.
   - Bound the ratio to `[0.0, 5.0]` range to prevent extreme outliers.
3. Add `self._last_signal_scalar = 0.0` to `__init__` and update it in `read()`.
4. Keep `self._last_force_n` update in `read()` unchanged.

**Validation:** Write test `test_surrogate_infer_force_reflects_reading_ratio` in test_sensor_physics_models.py:
- Build a SurrogateSensor with a known artifact (or use deterministic fallback).
- Call `read(1.0)` then `infer_force(modified_reading)` and assert the returned force scales proportionally.

### Task 2: Fix AnalyticalPneumaticSensor.infer_force quadratic edge case — P1

**Problem:** When `voltage < c0` (sub-threshold), the quadratic solver produces `depth_m = 0.0`
silently. No diagnostic; control loop cannot distinguish "no contact" from "below detection threshold."

**Required fix:**
1. After the quadratic solve, if `depth_m <= 0.0` and `voltage > 0.0` and `voltage < c0`:
   - Still return `0.0` (correct behavior — below threshold is genuinely zero force).
   - BUT add a `self._last_infer_below_threshold = True` flag that can be queried.
2. Reset `self._last_infer_below_threshold = False` at the start of each `infer_force()` call and in `reset()`.
3. This is observability-only — no behavioral change to force output.

**Validation:** Write test `test_analytical_infer_force_below_threshold_flag` in test_sensor_physics_models.py:
- Build sensor with known c0=0.0, c1=3000.0, c2=0.0.
- Call `infer_force(-0.5)` and assert returns 0.0 AND `_last_infer_below_threshold is True`.
- Call `infer_force(1.0)` and assert returns > 0.0 AND `_last_infer_below_threshold is False`.

### Task 3: Document and guard _aggregate_tactile_force negative clamping — P1

**Problem:** `max(0.0, float(v))` silently clamps negative forces. Currently correct for
signed-MuJoCo-force × sensor_force_signs semantics, but fragile if future sensors produce
negative-offset baselines.

**Required fix:**
1. In `_aggregate_tactile_force` (sensor.py), add an inline comment: `# Clamp to >=0: signed forces from sensor_force_signs where negative = wrong-side contact.`
2. Add a dedicated `_aggregate_tactile_force_allow_negative` variant that returns raw mean (for future use).
3. Do NOT change the behavior of the existing method — this is forward preparation only.

**Validation:** Write test `test_aggregate_tactile_force_clamps_negative_values` in a new or existing test file:
- Confirm `_aggregate_tactile_force([1.0, -0.5, 0.3])` returns `mean([1.0, 0.0, 0.3])`.
- Confirm the static method is accessible.

## Post-Validation

Run:
```bash
python -m pytest src/tests/test_sensor_physics_models.py -q
```

Confirm all existing tests still pass and new tests pass.

## Definition of Done

- [ ] SurrogateSensor.infer_force returns reading-proportional force (not stale ideal).
- [ ] SurrogateSensor has `_has_inverse = False` property and `_last_signal_scalar` state.
- [ ] AnalyticalPneumaticSensor has `_last_infer_below_threshold` observability flag.
- [ ] _aggregate_tactile_force is documented and has a companion `_allow_negative` variant.
- [ ] All new tests pass; all existing test_sensor_physics_models tests pass.
- [ ] No behavioral change in the existing force pipeline (force values are identical for existing usage).

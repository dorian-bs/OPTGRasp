---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, fidelity, warmup, noise, debug]
decision: 6A
---

# Prompt 6A — Optimization Fidelity Profile and Warmup Fast-Forward

## Prompt Text

You are executing OPT optimization throughput overhaul batch 6A.

Objective:
- Add an "optimization" fidelity profile with aggressive MPC stride decimation
  and reduced overhead settings.
- Replace wall-time warmup waiting with physics-only fast-forward.
- Add noise-lite mode for optimization that reduces per-step noise computation.
- Make debug dict construction lazy (only when requested).
- Estimated impact: 10-25% total optimization throughput improvement.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.
- Read /memories/repo/runtime_fidelity_profile_scheduler_2026_04_03.md for fidelity profile conventions.

Primary scope:
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (fidelity profiles, timing)
- `src/robot_grasp/ui/runtime/physics/thread.py` (warmup, debug dict)
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (noise computation)
- `src/robot_grasp/ui/runtime/shared/defaults.py` (fidelity defaults)

## Problem Analysis

### Fidelity profiles today

Three profiles exist: `faithful`, `balanced`, `throughput`.
Each defines MPC stride decimation and sim batch sizes.

Optimization always uses one of these, but the profiles were designed for interactive UI.
None is tuned for headless batch evaluation where:
- No human is watching (stride artifacts don't matter visually).
- Force tracking only needs to be good enough for fitness ranking.
- Contact physics must be accurate (fitness validity).

### Warmup overhead

After each candidate reset, `post_reset_warmup_s = 0.08` wall-seconds of settling
time is enforced via a wall-time sleep. At x15 speed scale, this is ~1.2 sim_seconds.

Problem: the warmup uses `time.sleep(0.08)` which is actual wall-time waiting.
Since the physics thread is already running at x15, the warmup could instead
fast-forward the physics simulation (run mj_step without controller or metric
accumulation) and complete in <<0.08 wall-seconds.

At 80 candidates: 80 × 0.08s = 6.4 wall-seconds per generation of pure sleep.

### Noise computation overhead

`_apply_sensor_measurement_noise()` applies 4 noise components per sensor per step:
- White noise (Gaussian sample)
- Pink noise (IIR filter state update)
- Quantization noise (floor/ceil)
- Impulse noise (Bernoulli + uniform)

During optimization with ideal sensors, noise is not applied. But even checking
the noise mode and branching has per-step cost. With non-ideal sensors in optimization,
full noise is computed even though optimization fitness is robust to noise
(it averages over many steps).

A "noise-lite" mode could use only white noise (1 component instead of 4),
reducing per-step noise cost by ~75% while preserving statistical properties.

### Debug dict overhead

Every physics step builds a debug dict with ~15-20 keys for dashboard visualization.
During optimization, this dict is never read. The dict construction involves string
formatting and NumPy array copies.

## Implementation Plan

### Step 1: Optimization fidelity profile

Add a fourth profile `"optimization"`:

```python
FIDELITY_PROFILES = {
    "faithful": {"mpc_stride_divisor": 1, "sim_batches": 1},
    "balanced": {"mpc_stride_divisor": 8, "sim_batches": 4},
    "throughput": {"mpc_stride_divisor": 4, "sim_batches": 8},
    "optimization": {
        "mpc_stride_divisor": 6,  # aggressive but not extreme
        "sim_batches": 8,
        "noise_mode": "lite",
        "debug_dict": False,
        "warmup_mode": "fast_forward",
    },
}
```

Auto-select `optimization` profile when `optimization_running == True`:
```python
def _effective_fidelity_profile(self, snap):
    if snap.optimization_running:
        return "optimization"
    return snap.fidelity_profile
```

### Step 2: Warmup fast-forward

Replace sleep-based warmup with physics-only fast-forward:

```python
def _fast_forward_warmup(self, warmup_sim_s):
    """Run physics without controller or metrics for warmup settling."""
    nsteps = int(warmup_sim_s / self.env.sim_dt)
    for _ in range(nsteps):
        mujoco.mj_step(self.env.model, self.env.data)
    mujoco.mj_forward(self.env.model, self.env.data)
```

This processes the full warmup in microseconds instead of 80ms wall-time.

**Settling quality**: The warmup purpose is letting contact forces stabilize after
reset. Fast-forwarding physics achieves the same settling since contact dynamics
are computed. Controller output during warmup is typically zero or near-zero,
so skipping it doesn't affect settling quality.

### Step 3: Noise-lite mode

Add a `noise_mode` parameter to sensor mixin:

```python
def _apply_sensor_measurement_noise_lite(self, value, noise_scale):
    """Single white-noise component for optimization."""
    if noise_scale <= 0:
        return value
    return value + np.random.normal(0, noise_scale * self._dt_noise_factor)
```

Route based on profile:
```python
if self._noise_mode == "lite":
    return self._apply_sensor_measurement_noise_lite(value, noise_scale)
return self._apply_sensor_measurement_noise(value, noise_scale)
```

### Step 4: Lazy debug dict

Gate debug dict construction behind a flag:

```python
if self._build_debug_dict:
    self._debug = {
        "force_target": target,
        "force_measured": measured,
        ...
    }
```

Set `_build_debug_dict = False` when optimization fidelity profile is active.

### Step 5: Profile auto-selection

In the physics thread startup for optimization:

```python
def _configure_for_optimization(self):
    """Apply optimization fidelity profile settings."""
    self._noise_mode = "lite"
    self._build_debug_dict = False
    self._warmup_mode = "fast_forward"
```

Reset to defaults when optimization stops.

## Realism Impact

- **MPC stride decimation**: Intentional tradeoff. stride=6 means MPC runs at
  ~83 Hz instead of 500 Hz. Force tracking quality decreases slightly but fitness
  ranking is preserved because all candidates see the same decimation.
- **Noise-lite**: Single white noise component preserves stochastic character.
  Pink noise and impulse noise are secondary effects that don't affect fitness ranking.
- **Fast-forward warmup**: Same physics stepping, just without controller. Equivalent
  settling quality while eliminating wall-time waste.
- **Debug dict**: No realism impact. Pure overhead elimination.

## Implementation Checklist

1. [ ] Add `"optimization"` profile to fidelity profile registry.
2. [ ] Add `_effective_fidelity_profile()` auto-selector.
3. [ ] Implement `_fast_forward_warmup()` in PhysicsThread.
4. [ ] Replace `time.sleep(post_reset_warmup_s)` with fast-forward when profile active.
5. [ ] Add `_apply_sensor_measurement_noise_lite()` method.
6. [ ] Add `_noise_mode` flag routing in sensor mixin.
7. [ ] Gate debug dict construction behind `_build_debug_dict` flag.
8. [ ] Wire profile settings into `_configure_for_optimization()`.
9. [ ] Reset settings on optimization stop.
10. [ ] Add `optimization` profile to fidelity profile tests.

## Validation Commands

```bash
# Fidelity profiles
python -m pytest src/tests/test_defaults_modules.py -q

# Runtime speed scaling
python -m pytest src/tests/test_optimization_runtime_speed_scale.py -q

# Controller lifecycle
python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Sensor noise
python -m pytest src/tests/test_sensor_noise_component_canonical_persistence.py -q

# Full runtime
python -m pytest src/tests/test_runtime_sample_queue.py -q
```

## Exit Criteria

1. `"optimization"` fidelity profile exists with documented stride/batch settings.
2. Warmup uses fast-forward physics instead of wall-time sleep.
3. Noise-lite mode applies single white noise component.
4. Debug dict is not constructed during optimization.
5. Profile auto-selects during optimization and resets on stop.
6. All fidelity and noise tests pass.
7. Fitness ranking equivalent between optimization and faithful profiles.

---
type: prompt
status: active
updated: 2026-04-09
tags: [gpu, force-intent, jax, control]
depends-on: []
---

# Prompt 1 — Force Intent Policy in JAX

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/robotics/control/force_intent.py` and
> `src/robot_grasp/robotics/control/defaults.py`.

## Objective

Create `src/robot_grasp/optimization/gpu/force_intent_jax.py` that replicates
the CPU `ForceIntentPolicy` as pure-JAX functions compatible with
`jax.lax.scan` and `jax.vmap`.

## What to Implement

### 1. Phase Selection

```python
def select_phase(
    current_force: jnp.ndarray,   # scalar
    target_force: jnp.ndarray,    # scalar
    config: jnp.ndarray,          # packed config params
) -> jnp.ndarray:
    """Return phase ID: 0=PRECONTACT, 1=TRACK, 2=RELEASE."""
```

Logic (mirror `force_intent.py:224-231`):
- If `target_force <= zero_target_touch_threshold (0.01)` → RELEASE (2)
- Elif `current_force < pre_contact_force_threshold (0.05)` → PRECONTACT (0)
- Else → TRACK (1)

### 2. Release Contact State Update

```python
def update_release_contact_state(
    state: jnp.ndarray,           # [filtered_force, in_contact, contact_steps, nocontact_steps]
    current_force: jnp.ndarray,   # scalar
    config: jnp.ndarray,          # packed config params
) -> jnp.ndarray:
    """Update debounced contact detection state. Return new state."""
```

State: `[filtered_force, in_contact_flag, contact_steps, nocontact_steps]`

Logic (mirror `force_intent.py:165-200`):
1. `measured = max(0, current_force - noise_floor)` where noise_floor=0.04
2. `filtered = alpha * measured + (1-alpha) * state[0]` where alpha=0.35
3. `enter_thr = threshold + hysteresis = 0.10 + 0.02 = 0.12`
4. `exit_thr = threshold - hysteresis = 0.10 - 0.02 = 0.08`
5. If in_contact: increment nocontact if filtered < exit_thr, transition if >= 3
6. If not in_contact: increment contact if filtered >= enter_thr, transition if >= 3

Use `jnp.where` for all branches — no Python if/else.

### 3. Precontact Command

```python
def precontact_command(
    last_output: jnp.ndarray,
    target_force: jnp.ndarray,
    dt: jnp.ndarray,
    output_limit: jnp.ndarray,
    max_velocity: jnp.ndarray,
    config: jnp.ndarray,
) -> tuple[jnp.ndarray, jnp.ndarray]:
    """Return (command_du, new_output) for precontact phase."""
```

Logic (mirror `force_intent.py:233-258`):
1. `desired = tanh(target / force_scale) * output_limit` where force_scale=2.0
2. Low-force floor: if target > 0.01, ramp = (target - 0.01) / (0.10 - 0.01),
   min_ratio = 0.3 * ramp, desired = max(desired, output_limit * min_ratio)
3. Rate limit: `max_du = max_velocity * velocity_scale * dt`
4. `command_du = clip(desired - last_output, -max_du, max_du)`
5. `new_output = clip(last_output + command_du, -output_limit, output_limit)`

### 4. Release Command

```python
def release_command(
    last_output: jnp.ndarray,
    current_force: jnp.ndarray,
    target_force: jnp.ndarray,
    dt: jnp.ndarray,
    output_limit: jnp.ndarray,
    max_velocity: jnp.ndarray,
    in_contact: jnp.ndarray,      # from release contact state
    config: jnp.ndarray,
) -> jnp.ndarray:
    """Return new_output for release phase."""
```

Logic (mirror `force_intent.py:268-313`):
1. Compute `release_open_ratio`:
   - If near-zero target (≤ 0.01): ratio = 0.01
   - Else: norm = |target| / 2.0, eased = 1 - exp(-2.5 * norm),
     ratio = 0.20 + 0.50 * eased
2. `desired_open = -output_limit * ratio`
3. Contact-aware velocity: scale = 0.35 if in_contact else 1.0
4. `max_du = max_velocity * dt * scale`
5. `command_du = clip(desired_open - last_output, -max_du, max_du)`
6. `updated = last_output + command_du`
7. Hold nonneg: if in_contact and target < -1e-6: `updated = max(0, updated)`
8. `new_output = clip(updated, -output_limit, output_limit)`

### 5. Enforce Tracking Bounds

```python
def enforce_tracking_bounds(
    output: jnp.ndarray,
    target_force: jnp.ndarray,
) -> jnp.ndarray:
    """Clamp output >= 0 for non-release targets."""
```

Logic: `jnp.where(target_force >= -1e-6, jnp.maximum(output, 0.0), output)`

### 6. Config Packing

```python
def pack_force_intent_config(
    pre_contact_force_threshold: float = 0.05,
    pre_contact_force_scale: float = 2.0,
    pre_contact_velocity_scale: float = 1.0,
    zero_target_touch_threshold: float = 0.01,
    release_contact_threshold: float = 0.10,
    release_contact_hysteresis: float = 0.02,
    release_contact_confirm_steps: int = 3,
    release_noise_force_floor: float = 0.04,
    release_contact_filter_alpha: float = 0.35,
    release_contact_velocity_scale: float = 0.35,
    release_hold_nonnegative: bool = True,
    release_full_scale_force: float = 2.0,
    release_base_open: float = 0.20,
    release_extra_open: float = 0.50,
    release_curve_gain: float = 2.5,
    low_force_target_threshold: float = 0.10,
    low_force_precontact_output_ratio: float = 0.3,
    zero_target_release_open_ratio: float = 0.01,
) -> jnp.ndarray:
    """Pack all 18 active force-intent config params into a flat array."""
```

Define named index constants (like `_FI_PRE_CONTACT_THRESH = 0`, etc.) for
readability.

## Integration into Evaluator

In `evaluator.py`'s `scan_body`:

```python
# After sensor step, before controller step:
phase = select_phase(measured, target_force, fi_config)

# Branch on phase using jax.lax.switch or jnp.where:
# phase==0 (PRECONTACT): precontact_command → output, skip controller
# phase==1 (TRACK): run PID/MPC, then enforce_tracking_bounds
# phase==2 (RELEASE): update_release_contact_state, release_command → output
```

Add `force_intent_state` (release contact state) to the scan carry.

## Tests

Create `src/tests/test_gpu_force_intent.py` with:

1. **Phase selection**: test all 3 phases with boundary values
2. **Precontact ramp**: verify tanh mapping and low-force floor
3. **Release contact hysteresis**: verify 3-step debounce, enter/exit thresholds
4. **Release command**: verify contact-aware velocity, hold-nonneg
5. **CPU equivalence**: Run identical force sequences through CPU
   `ForceIntentPolicy` and JAX functions, compare outputs within 1e-4

## Verification

```bash
python -m pytest src/tests/test_gpu_force_intent.py -q
python -m pytest src/tests/test_gpu_batch_evaluator.py -q
python -m pytest src/tests -q
```

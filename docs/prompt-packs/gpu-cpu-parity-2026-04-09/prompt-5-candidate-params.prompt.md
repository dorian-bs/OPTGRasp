---
type: prompt
status: active
updated: 2026-04-09
tags: [gpu, candidate, parameters, jax]
depends-on: [prompt-1, prompt-2, prompt-4]
---

# Prompt 5 — Full Candidate Parameter Application

> **Read first**: `shared-context.md`, then
> `src/robot_grasp/optimization/variables/registry.py`,
> `src/robot_grasp/ui/dashboard/analysis/workers.py:152-397`,
> `src/robot_grasp/optimization/gpu/batching.py`.

## Objective

Update the GPU evaluator to apply the complete candidate parameter set,
matching what the CPU worker does when configuring a simulation run.

## Current State

`batching.py:apply_candidate_ctrl_params()` extracts only:
- `controller_type`, `pid_kp/ki/kd`, `mpc_q/r/lf/ld/horizon`
- `target_force`, `output_limit`, `max_velocity`

## Missing Candidate Parameters

### 1. Controller Input Filter (Per-Candidate)

CPU candidates specify:
- `controller_input_filter_method`: "lpf", "abg", "robust_lpf"
- `controller_input_filter_alpha/beta/gamma`: filter coefficients

**Implementation**: Create `src/robot_grasp/optimization/gpu/input_filter_jax.py`:

```python
def lpf_step(state, measurement, alpha):
    """Low-pass filter: y = alpha*x + (1-alpha)*y_prev."""
    filtered = alpha * measurement + (1.0 - alpha) * state
    return filtered, filtered

def abg_step(state, measurement, alpha, beta, gamma, dt):
    """Alpha-beta-gamma predictive filter."""
    # state = [position, velocity, acceleration]
    predicted_pos = state[0] + state[1]*dt + 0.5*state[2]*dt*dt
    residual = measurement - predicted_pos
    new_pos = predicted_pos + alpha * residual
    new_vel = state[1] + (beta / dt) * residual
    new_acc = state[2] + (2.0 * gamma / (dt * dt)) * residual
    return jnp.array([new_pos, new_vel, new_acc]), new_pos

def filter_step(state, measurement, method_id, alpha, beta, gamma, dt):
    """Dispatch to filter method. method_id: 0=lpf, 1=abg, 2=robust_lpf."""
    # Use jax.lax.switch for dispatch
```

Add filter state to the scan carry. Apply filter **before** sensor output
reaches the controller.

### 2. Controller Sampling Rate

CPU candidates specify `controller_sampling_rate_hz` (20–120 Hz).

**Implementation**: The simulation runs at `1/sim_dt` Hz (typically 500 Hz).
The controller should only update every `N = round(1 / (rate_hz * sim_dt))`
physics steps. Between controller updates, hold the previous output.

In `scan_body`:
```python
ctrl_period = jnp.round(1.0 / (sampling_rate_hz * dt)).astype(jnp.int32)
should_update = (step_idx % ctrl_period) == 0
# Only run controller when should_update, else hold previous output
new_cs = jnp.where(should_update, updated_cs, c_states)
ctrl_out = jnp.where(should_update, new_ctrl_out, prev_ctrl_out)
```

### 3. Pre-Contact Velocity Scale

CPU candidates specify `pre_contact_velocity_scale` (0.05–2.0).

**Implementation**: Pass through to force intent config when packing
per-candidate parameters. If force intent config is per-batch (not
per-candidate), use the batch's majority or mean value.

### 4. Per-Candidate Sensor Family (Stretch)

CPU candidates specify `family` (IDEAL/P1/N1/A2).

**Current simplification**: All candidates in a batch use the same sensor
family (from evaluator config). This is acceptable for most optimization
runs where the sensor hardware is fixed.

**If implementing**: Group candidates by sensor family and run separate
GPU batches per group. This increases implementation complexity but
enables sensor co-optimization.

### 5. Per-Candidate PID Filter Alphas

CPU PID uses configurable `measurement_alpha` and `derivative_alpha`.
GPU PID hardcodes 0.8 and 0.3.

**Implementation**: Add `measurement_alpha` and `derivative_alpha` to
the PID step signature. Extract from candidate config or use defaults.

Update `pid_step` signature:
```python
def pid_step(state, measured, target, dt, kp, ki, kd, output_limit,
             max_velocity, meas_alpha, deriv_alpha):
```

### 6. Update `apply_candidate_ctrl_params`

Extend the extraction to include all new params:
```python
def apply_candidate_ctrl_params(candidate: dict) -> dict:
    return {
        # Existing
        "controller_type": ...,
        "pid_kp": ..., "pid_ki": ..., "pid_kd": ...,
        "mpc_q": ..., "mpc_r": ..., "mpc_lf": ..., "mpc_ld": ...,
        "mpc_horizon": ...,
        "target_force": ..., "output_limit": ..., "max_velocity": ...,
        # New
        "input_filter_method": candidate.get("controller_input_filter_method", "lpf"),
        "input_filter_alpha": candidate.get("controller_input_filter_alpha", 0.2),
        "input_filter_beta": candidate.get("controller_input_filter_beta", 0.1),
        "input_filter_gamma": candidate.get("controller_input_filter_gamma", 0.01),
        "sampling_rate_hz": candidate.get("controller_sampling_rate_hz", 75.0),
        "pre_contact_velocity_scale": candidate.get("pre_contact_velocity_scale", 1.0),
        "pid_meas_alpha": candidate.get("pid_measurement_alpha", 0.25),
        "pid_deriv_alpha": candidate.get("pid_derivative_alpha", 0.2),
    }
```

## Integration Order

1. Create `input_filter_jax.py` with LPF and ABG
2. Update `apply_candidate_ctrl_params` to extract all params
3. Update `pid_jax.py` to accept configurable alphas
4. Update `evaluator.py` scan loop to:
   a. Apply input filter before controller
   b. Implement controller sub-stepping (sampling rate)
   c. Pass force intent velocity scale from candidate
5. Update tests

## Tests

1. **LPF equivalence**: Known signal → verify LPF output matches CPU
2. **ABG equivalence**: Known signal with velocity → verify ABG output
3. **Controller sub-stepping**: 500 Hz physics, 50 Hz controller → verify
   output held between updates
4. **PID configurable alphas**: Different alphas → different outputs

## Verification

```bash
python -m pytest src/tests/test_gpu_batch_evaluator.py -q
python -m pytest src/tests -q
```

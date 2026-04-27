---
type: prompt
status: active
updated: 2026-04-09
tags: [gpu, mpc, jax, constraints, contact]
depends-on: []
---

# Prompt 4 — MPC Constraint and Contact Mode Parity

> **Read first**: `shared-context.md`, then
> `src/robot_grasp/robotics/control/mpc.py` (lines 40-189 for QP build,
> 447-530 for solver, 670-923 for update method).

## Objective

Upgrade the GPU MPC to include anti-slip constraints, cumulative output
bounds, soft contact mode detection, and DT-scaled observer gains.

## Current Limitations

The GPU MPC in `mpc_jax.py` uses a simplified box-constrained QP:
- Only bounds on individual `dU[k]`
- No force minimum (anti-slip)
- No cumulative output bound
- Fixed observer gains (no DT scaling or contact mode switching)

## What to Implement

### 1. Anti-Slip Force Minimum Constraints

**CPU reference** (`mpc.py:829-858`):
```python
f_min_slip = (block_mass * 9.81) / (2 * friction_coeff) * safety_margin
# For each horizon step k:
# F_pred[k+1] >= f_min_slip (when target > low_force_threshold)
```

**JAX implementation**: Reformulate as a penalty in the QP cost (since
projected gradient can't handle arbitrary linear constraints directly):

```python
# Add penalty for F_pred below f_min:
for k in range(N):
    violation = jnp.maximum(f_min - F_pred[k+1], 0.0)
    cost += penalty_weight * violation**2
```

Where `penalty_weight` should be large (e.g., 1000.0) to make violations
very costly. This is a **quadratic penalty relaxation** of the hard
constraint — standard for box-only QP solvers.

**Alternative**: Implement the reduced QP with the force constraint absorbed
into the dU bounds. Since `F_pred[k+1] = F_est + sum(stiffness_i * dU_i * dt)`,
the constraint `F_pred[k+1] >= f_min` translates to a lower bound on the
cumulative dU sum, which can be expressed as tighter box bounds.

### 2. Cumulative Output Bounds

**CPU reference** (`mpc.py:860-870`):
```python
# For each k:
# -output_limit <= u_current + sum_{i=0}^k dU[i]*dt <= output_limit
```

**JAX implementation**: Add to QP cost as penalty, or compute conservative
per-step dU bounds that guarantee feasibility:

```python
# Tighten dU bounds based on remaining output budget:
remaining_budget_pos = output_limit - last_output
remaining_budget_neg = -output_limit - last_output
# For step 0: dU[0]*dt must be in [remaining_neg, remaining_pos]
# Implies: dU[0] in [remaining_neg/dt, remaining_pos/dt]
```

This is easier to implement as pre-computed tighter box bounds per step.

### 3. DT-Scaled Observer Gains

**CPU reference** (`mpc.py:698-717`):
```python
def _dt_scaled_observer_gain(nominal_gain, dt_eff, nominal_dt):
    g = clip(nominal_gain, 0, 0.999999)
    return 1.0 - (1.0 - g) ** (dt_eff / nominal_dt)
```

**Current GPU** (`mpc_jax.py:_update_observer`): Uses raw `Lf` and `Ld`
directly without DT scaling.

**Fix**: Mirror the CPU formula in `_update_observer`:
```python
l_f_eff = 1.0 - (1.0 - jnp.clip(Lf, 0, 0.999999)) ** (dt / nominal_dt)
l_d_eff = 1.0 - (1.0 - jnp.clip(Ld, 0, 0.999999)) ** (dt / nominal_dt)
```

### 4. Soft Contact Mode Detection (OPTIONAL — mark as stretch)

**CPU reference** (`mpc.py:600-660`):
- State machine: NO_CONTACT → RIGID ↔ SOFT_ELASTIC
- Rise-rate calculation: `|F_curr - F_prev| / dt`
- Hysteresis thresholds: rise_threshold=0.05, hysteresis=0.0125
- Debounce: soft_confirm=3, rigid_confirm=2
- Gain switching: soft mode uses (0.12, 0.04) vs nominal (Lf, Ld)

This is lower priority because:
- Most optimization scenarios don't trigger mode transitions
- The observer gain difference is modest
- Adding state machine to JIT increases carry state and branching

**If implementing**: Add `contact_mode_state` to MPC carry:
`[last_force, soft_candidate_steps, rigid_candidate_steps, current_mode]`

### 5. MPCParams Update

Add new parameters to `MPCParams`:
```python
block_mass: float = 0.01
friction_coeff: float = 1.0
nominal_dt: float = 0.02
slip_penalty_weight: float = 1000.0
```

Update `as_array()` and unpacking to include these.

## Tests

Add to `test_gpu_batch_evaluator.py` or create new test file:

1. **DT-scaled observer**: Known dt, nominal_dt, gain → verify scaled gain
   matches CPU `_dt_scaled_observer_gain` within 1e-5
2. **Anti-slip penalty**: Set up QP where optimal without penalty violates
   f_min → verify penalty pushes solution above f_min
3. **Cumulative output bounds**: dU sequence that would exceed output_limit
   → verify tightened bounds prevent violation
4. **Observer convergence**: Run observer with known force ramp → verify
   `F_est` converges to actual force within N steps

## Verification

```bash
python -m pytest src/tests/test_gpu_batch_evaluator.py -q
python -m pytest src/tests -q
```

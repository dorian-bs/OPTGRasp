---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, mpc, solver, qp]
decision: 1A
---

# Prompt 1A — MPC Solver Replacement: IPOPT → QP + Symbolic Caching

## Prompt Text

You are executing OPT optimization throughput overhaul batch 1A.

Objective:
- Replace IPOPT (generic NLP interior-point solver) with a QP-native solver for the MPC force controller.
- Cache the CasADi symbolic graph so it is built once and reused across controller resets.
- Add configurable MPC horizon cap for optimization runs.
- This is the highest-impact single change: 10-50x speedup per MPC solve.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.

Primary scope:
- `src/robot_grasp/robotics/control/mpc.py` (main target)
- `src/robot_grasp/robotics/control/defaults.py` (new constants)
- `src/robot_grasp/ui/runtime/shared/defaults.py` (optimization horizon cap preference)

## Problem Analysis

### Current architecture (`mpc.py`)

The MPC formulation is:
```
minimize   Q*(F_pred - f_ref)² + R*(dU - d_u_s)²
subject to F_pred[k+1] = F_pred[k] + dt*(stiffness*dU[k] + d_est/dt_nominal)
           -max_du ≤ dU[k] ≤ max_du
           -output_limit ≤ U[k] ≤ output_limit
           F_pred[k+1] ≥ min_f[k]
```

This is a **standard constrained QP**: quadratic cost, linear dynamics, box constraints,
linear minimum-force constraints.

Current solver: CasADi `Opti` + IPOPT (`max_iter=100, tol=1e-3`).
IPOPT is a generic nonlinear interior-point method. It does not exploit the QP structure.

The `Opti` symbolic graph is rebuilt from scratch in `RobustGraspMPC.__init__` (L48-190).
This is called on every `init_controllers()` which fires on every candidate reset.

### Why IPOPT is wrong for this problem

1. **Algorithm mismatch**: IPOPT solves NLPs. QP solvers (qpOASES, OSQP) are
   purpose-built for quadratic programs. They converge in 1-5 iterations from a
   warm-started solution vs IPOPT's 10-30.
2. **No native warm-start**: IPOPT's interior-point method cannot efficiently
   warm-start from a shifted previous solution. Active-set QP solvers (qpOASES)
   can, making consecutive solves nearly free.
3. **Per-solve overhead**: IPOPT's per-iteration cost includes Hessian factorization
   and barrier management that QP solvers skip entirely.

### Performance baseline

From profiling artifact (2026-04-03):
- At x15 speed scale, `controller_advance` is 36.1% of loop time
- IPOPT solve: ~0.5-2ms per call at horizon 10-30
- At 50 Hz controller rate with stride 4: ~187 solves/wall-second

## Implementation Plan

### Step 1: QP solver swap

Replace the IPOPT solver configuration:
```python
# BEFORE (L186)
p_opts = {"expand": True, "print_time": False}
s_opts = {"max_iter": 100, "print_level": 0, "tol": 1e-3, "acceptable_tol": 1e-2}
self.opti.solver("ipopt", p_opts, s_opts)

# AFTER — use qpOASES via CasADi's conic interface
# CasADi's Opti class supports 'qpoases' directly:
p_opts = {"expand": True, "print_time": False}
s_opts = {"printLevel": "none", "nWSR": 250}
self.opti.solver("qpoases", p_opts, s_opts)
```

CasADi prerequisites:
- CasADi ships with qpOASES built-in for most installations.
- Verify availability: `import casadi; print(casadi.conic_options('qpoases'))`.
- If qpOASES is not available, try OSQP: `self.opti.solver("osqp", ...)`.
- Keep IPOPT as explicit fallback with structured log warning.

**Critical constraint**: The `F_pred[k+1] >= min_f[k]` constraint is linear.
The dynamics `f_next = F_pred[k] + dt*(stiffness*dU[k] + d_est/dt_nominal)` involve
`stiffness = k0 + k1*F_pred[k]` which makes the dynamics **bilinear** (product of
decision variable F_pred[k] and decision variable dU[k]).

This means the current formulation is **NOT a QP** — it is an NLP due to the
`k1 * F_pred[k] * dU[k]` term.

Two resolution paths:
1. **Linearize**: Use the previous solution's F_pred as the stiffness linearization
   point: `stiffness_k = k0 + k1 * F_prev[k]` (makes it a QP). Run 1-2 SQP
   iterations for refinement. This is standard in MPC and preserves force tracking.
2. **Fix stiffness per solve**: Use `stiffness = k0 + k1 * f_ref[k]` (reference-based).
   Already used for the `d_u_s` steady-state term. Eliminates bilinearity entirely.

**Recommended**: Option 2 (reference-based stiffness) because it is already used
for the steady-state feedforward term and produces consistent dynamics. This is an
**intentional behavior change** that simplifies the dynamics model while preserving
force tracking quality.

If option 2 is used, the problem becomes a proper QP:
```
F_pred[k+1] = F_pred[k] + dt * ((k0 + k1*f_ref[k]) * dU[k] + d_est/dt_nominal)
```
All constraints are then linear in decision variables (dU, F_pred).

### Step 2: Symbolic graph caching

The CasADi `Opti` graph should be built once and reused:
```python
# Class-level or module-level cache keyed on (horizon, output_limit)
_OPTI_CACHE = {}

def _get_or_build_opti(self):
    key = (self.N, self.output_limit)
    if key in _OPTI_CACHE:
        cached = _OPTI_CACHE[key]
        self.opti = cached["opti"]
        self.dU = cached["dU"]
        ...
        return
    # Build new graph (existing __init__ body)
    ...
    _OPTI_CACHE[key] = {"opti": self.opti, "dU": self.dU, ...}
```

**Caution**: CasADi `Opti` objects are stateful. The cache must store the solver
function, not the Opti instance directly. Use `self.opti.to_function(...)` to
create a reusable solver function, or restructure to use the lower-level `nlpsol`/
`conic` API which naturally separates structure from data.

Alternative (simpler): Keep current `Opti` per-instance but move the symbolic
construction to a `_build_solver()` method. Call it only when `horizon` or
`output_limit` actually change. Track a `_solver_signature` tuple for invalidation.

### Step 3: Optimization MPC horizon cap

Add to `defaults.py`:
```python
DEFAULT_OPTIMIZATION_MPC_HORIZON_CAP = 30
OPTIMIZATION_MPC_HORIZON_CAP_MIN = 5
OPTIMIZATION_MPC_HORIZON_CAP_MAX = 200
```

Apply cap in `init_controllers()` when `optimization_running == True`:
```python
if optimization_running:
    horizon = min(horizon, optimization_mpc_horizon_cap)
```

Add preference to `optimization_preferences_defaults()`.

### Step 4: Warm-start infrastructure

After switching to qpOASES, enable warm-start:
```python
# Use previous shifted solution as initial guess
# qpOASES with active-set method will converge in 1-5 iterations
shifted_du = np.append(prev_du[1:], prev_du[-1])
self.opti.set_initial(self.dU, shifted_du)
```

This already exists in the code but IPOPT ignores it. qpOASES uses it natively.

## Realism Impact

- **QP solver swap**: None — same optimal solution, same constraints, just faster algorithm.
- **Stiffness linearization**: Low — using reference-based stiffness is a mild approximation
  that is already used for the feedforward term. Force tracking quality is preserved
  because the observer adapts to model mismatch.
- **Horizon cap**: Low — shorter horizons during optimization affect preview behavior
  but not fitness ranking (candidates are compared under identical conditions).

## Implementation Checklist

1. [ ] Verify CasADi qpOASES availability in current venv.
2. [ ] Linearize stiffness in dynamics constraint (option 2: reference-based).
3. [ ] Replace solver configuration from IPOPT to qpOASES.
4. [ ] Add IPOPT fallback with structured warning if qpOASES unavailable.
5. [ ] Add `_solver_signature` tracking to skip `Opti` rebuild when horizon/limits unchanged.
6. [ ] Add `DEFAULT_OPTIMIZATION_MPC_HORIZON_CAP` to control defaults.
7. [ ] Apply horizon cap in `init_controllers()` when optimization running.
8. [ ] Add preference to `optimization_preferences_defaults()`.
9. [ ] Preserve all existing fallback behavior (proportional error on solve failure).
10. [ ] Update MPC controller tests.

## Validation Commands

```bash
# Controller safety
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py -q

# Controller lifecycle
python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Force intent (phase detection must be unchanged)
python -m pytest src/tests/test_force_intent_policy.py -q

# Optimization fitness (ranking must be preserved)
python -m pytest src/tests/test_optimization_fitness_components.py -q

# Runtime profiling comparison (before/after)
python run/architecture/profile_unified.py \
   --suite scaling \
   --controller MPC \
   --scales 1,4,8,15 \
   --warmup 0.8 \
   --duration 2.2
```

## Exit Criteria

1. MPC solver uses qpOASES (or OSQP) instead of IPOPT.
2. Per-solve time reduced by >5x (measure with profiler).
3. Stiffness linearization is documented as intentional behavior change.
4. Symbolic graph is not rebuilt when horizon/limits are unchanged.
5. Optimization MPC horizon cap is configurable via preferences.
6. All controller tests pass.
7. Force tracking quality is equivalent (profiler shows same tracking error range).
8. IPOPT fallback exists with structured log warning.

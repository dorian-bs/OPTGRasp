---
type: prompt
status: active
updated: 2026-04-10
tags: [tech-debt, mpc, control, cache, pinch-task, exception-handling]
depends-on: [prompt-1-shared-state-decomposition]
---

# Prompt 6 -- MPC and Control Stack Cleanup

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/robotics/control/mpc.py` (full file -- focus on lines 199-213
> `_get_compiled_qp` cache key; lines 402/448 bare `Exception` catches;
> lines 784-969 `update()` method; lines 768-782 `_normalized_log_weight`),
> `src/robot_grasp/simulator/pinch_task.py` (full file -- 950 lines, focus on
> lines 468-472 backward-compat shims, lines 631-792 `_build_contact_context`).

## Objective

Fix the stale compiled QP cache, narrow exception catches to specific types,
decompose the 185-line `update()` method, address numerical fragility in the
MPC log-weight mapping, and begin extracting responsibilities from PinchTaskEnv
(currently 950/1000 lines).

## Background

The compiled QP cache keys on `(N, output_limit, optimization_mode)` but omits
`k0`/`k1` (stiffness parameters used in the linearization). When stiffness
changes, the cached QP from the previous linearization point is silently served,
producing incorrect constraint bounds. The `_init_compiled_qp` and
`_rebuild_solver` methods catch bare `Exception`, hiding CasADi-specific errors.
The `update()` method is 185 lines mixing control, observation, and solver
management. PinchTaskEnv is at 950 lines — one feature addition away from
violating governance.

## What to Implement

### 1. Fix compiled QP cache key to include `k0`, `k1`

In `mpc.py`, `_get_compiled_qp` (line 199), add stiffness params to the cache key:

```python
def _get_compiled_qp(
    self,
    N: int,
    output_limit: float,
    optimization_mode: bool,
    k0: float,
    k1: float,
) -> CompiledQP:
    key = (N, output_limit, optimization_mode, round(k0, 6), round(k1, 6))
    if key not in self._compiled_cache:
        self._compiled_cache[key] = self._build_compiled_qp(N, output_limit, k0, k1)
    return self._compiled_cache[key]
```

Round `k0`/`k1` to 6 decimal places to avoid float precision churn in the cache.

### 2. Replace bare `Exception` catches with CasADi-specific types

In `_init_compiled_qp` (line 448) and `_rebuild_solver` (line 402):

```python
# Replace:
except Exception:
# With:
except (RuntimeError, ValueError, ca.CasadiException):
    log_event("mpc_solver_build_failed", error=str(e), level="WARNING")
```

Check which exceptions CasADi actually raises by reading its Python bindings.
Common ones are `RuntimeError` for solver failures and `ValueError` for
dimension mismatches. If CasADi doesn't expose a specific exception class, use
`RuntimeError` (the most common CasADi error type).

### 3. Decompose `update()` (185 lines → focused methods)

Break the `update()` method into:

```python
def update(self, dt: float, measured_force: float, target_force: float, ...) -> float:
    """Top-level MPC step: observe, plan, act."""
    if not self._validate_dt(dt):
        return self.last_output

    self._sync_intent_policy(target_force, measured_force)
    phase = self._get_current_phase()

    if phase == ForceControlPhase.PRECONTACT:
        return self._precontact_step(dt, target_force)
    if phase == ForceControlPhase.RELEASE:
        return self._release_step(dt, target_force, measured_force)

    return self._tracking_step(dt, measured_force, target_force, ...)

def _tracking_step(self, dt, measured_force, target_force, ...) -> float:
    """Main tracking mode: observer update, QP solve, output bound."""
    self._update_observer(dt, measured_force)
    anti_slip = self._compute_anti_slip(measured_force)
    horizon_targets = self._fill_horizon(target_force)
    Q, R = self._compute_qr_weights(dt)
    raw_output = self._solve_qp(horizon_targets, Q, R, anti_slip)
    return self._bound_and_record(raw_output)
```

### 4. Replace `1e9` infinity proxy with proper QP constant

```python
QP_INFINITY = 1e20  # Safe infinity for qpOASES/OSQP solvers
```

Replace all `1e9` box-bound literals in `_build_compiled_qp` with `QP_INFINITY`.

### 5. Clean up `_normalized_log_weight` epsilon ladder

Replace the ad-hoc `1e-9`, `1.0001`, `1e-6` guards with a single well-documented
epsilon:

```python
_LOG_WEIGHT_EPSILON = 1e-9
_LOG_WEIGHT_RANGE_MIN_RATIO = 1.001  # Prevent degenerate log range

def _normalized_log_weight(self, raw: float, raw_min: float, raw_max: float, ...) -> float:
    """Map raw weight to [weight_min, weight_max] via log-scale normalization."""
    safe_max = max(raw_max, raw_min * _LOG_WEIGHT_RANGE_MIN_RATIO)
    # ...
```

### 6. Name inline weight bounds

Replace the bare literals in `update()` that call `_normalized_log_weight`:

```python
# MPC weight normalization bounds (at class or module level)
_Q_WEIGHT_MIN = 0.1
_Q_WEIGHT_MAX = 30.0
_R_WEIGHT_MIN = 0.02
_R_WEIGHT_MAX = 120.0
_ANTI_SLIP_FORCE_CAP = 4.0  # N
```

### 7. Begin PinchTaskEnv responsibility extraction

Extract the observation pipeline (lines 631-950) into a dedicated class to bring
the file under 800 lines and leave headroom:

**Extract `_build_contact_context` and observation logic** into
`src/robot_grasp/simulator/observation_pipeline.py`:

```python
class ObservationPipeline:
    """Build contact context and process sensor observations."""

    def __init__(self, env: PinchTaskEnv):
        self._env = env

    def build_contact_context(self, ...) -> dict:
        """Construct per-sensor contact context from MuJoCo contacts."""
        # ... extract from PinchTaskEnv._build_contact_context
```

PinchTaskEnv delegates to the pipeline:
```python
self._observation_pipeline = ObservationPipeline(self)
```

### 8. Remove backward-compat shims in PinchTaskEnv

Remove lines 468-472:
```python
# REMOVE: backward-compat re-exposure of ContactAnalyzer internals
self._sensor_body_descendants = self._contact_analyzer._sensor_body_descendants
self._body_to_sensors = self._contact_analyzer._body_to_sensors
```

Update any tests that reach through to `ContactAnalyzer` internals to use the
proper API instead.

## Tests

Modify existing MPC tests:

```python
# In test_mpc_controller.py
def test_compiled_qp_cache_invalidates_on_stiffness_change():
    """Cache hit requires matching k0/k1, not just horizon/output_limit."""
    mpc = RobustGraspMPC(...)
    qp1 = mpc._get_compiled_qp(N=10, output_limit=1.0, optimization_mode=False, k0=1000, k1=50)
    qp2 = mpc._get_compiled_qp(N=10, output_limit=1.0, optimization_mode=False, k0=2000, k1=100)
    assert qp1 is not qp2  # Different stiffness must produce different QPs

def test_qp_infinity_bound_not_clipped():
    """QP box bounds use 1e20 (safe) not 1e9 (unsafe for large horizons)."""
```

## Verification

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py -q
python -m pytest src/tests/test_pinch_task_xml_paths.py -q
python -m pytest src/tests/test_layer_constraints.py -q
```

After completion, verify file sizes:
```bash
wc -l src/robot_grasp/robotics/control/mpc.py
wc -l src/robot_grasp/simulator/pinch_task.py
```

Both must be under 1000 lines, with PinchTaskEnv having significant headroom.

## Checkpoint Summary

- [ ] Compiled QP cache key includes `k0`/`k1`
- [ ] Bare `Exception` catches in MPC replaced with specific types
- [ ] `update()` decomposed into phase-dispatch + `_tracking_step` + helpers
- [ ] `1e9` → `QP_INFINITY = 1e20`
- [ ] Log-weight epsilon ladder cleaned up and documented
- [ ] Inline weight bounds named as module-level constants
- [ ] PinchTaskEnv observation pipeline extracted (~150 lines saved)
- [ ] Backward-compat shims removed from PinchTaskEnv
- [ ] mpc.py under 1000 lines
- [ ] pinch_task.py under 850 lines
- [ ] All MPC tests pass; new cache invalidation test passes

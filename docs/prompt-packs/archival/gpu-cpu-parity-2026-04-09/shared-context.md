---
type: prompt-pack-context
status: active
updated: 2026-04-09
tags: [gpu, mjx, jax, optimization, parity]
---

# GPU–CPU Parity Prompt Pack — Shared Context

## Purpose

This prompt pack closes every behavioral gap between the GPU (MJX/JAX) and CPU
optimization evaluation paths so that **identical candidates evaluated on either
backend produce the same fitness within float32 tolerance**.

## Current GPU Implementation (as of 2026-04-09)

| File | Lines | What It Does |
|------|-------|-------------|
| `gpu/__init__.py` | 24 | Public exports |
| `gpu/availability.py` | 98 | JAX/MJX/GPU lazy detection |
| `gpu/pid_jax.py` | 103 | Pure-JAX PID (tracking phase only) |
| `gpu/mpc_jax.py` | 373 | Pure-JAX MPC with box-constrained QP |
| `gpu/sensors_jax.py` | 447 | IDEAL, P1, N1, A2 sensor models in JAX |
| `gpu/contact_jax.py` | 200 | Contact context extraction from MJX data |
| `gpu/batching.py` | 270 | CPU-side data prep, model compile, sensor helpers |
| `gpu/evaluator.py` | 507 | `GpuBatchEvaluator` — orchestrates batched sim loop |

**Total: ~2,022 lines of GPU code + 645 lines of tests (32 tests)**

## Complete Gap Inventory

### GAP 1 — Force Intent Policy (CRITICAL)

**Impact**: The CPU controller pipeline has a 3-phase state machine
(PRECONTACT → TRACK → RELEASE) that fundamentally changes controller
output.  The GPU path runs raw PID/MPC in tracking mode only.

**CPU behavior** (`force_intent.py`, 22 config parameters):
- **PRECONTACT** (force < 0.05 N): open-loop tanh ramp with velocity limiting
  and low-force close-floor support.
- **RELEASE** (target ≤ 0.01 N): contact-aware opening with debounced
  hysteresis (0.10 ± 0.02 N threshold, 3-step confirm, noise floor 0.04 N,
  LPF α=0.35). Hold-nonnegative safety when in contact.
- **TRACK**: closed-loop PID/MPC with `enforce_tracking_output_bounds` →
  clamps output ≥ 0 for positive targets.

**GPU missing**: Entire subsystem. No phase selection, no precontact ramp,
no release command, no contact detection state machine, no output nonneg
enforcement.

**State needed**: `ReleaseContactState` — `[filtered_force, in_contact_flag,
contact_steps, nocontact_steps]` = 4 scalars per batch element.

### GAP 2 — Scenario Trajectory Replay (CRITICAL)

**Impact**: CPU evaluates candidates against time-varying target force
profiles from scenario definitions. GPU uses a **fixed** target force for
the entire simulation, making optimization results non-transferable.

**CPU behavior** (`scenarios.py`, `ScenarioPlayer`):
- Scenarios define keyframe timeseries: `(time, force_target)` pairs.
- `ScenarioPlayer.sample(t)` interpolates via `np.interp` at any sim time.
- Candidates are evaluated across multiple scenarios and metrics aggregated.
- Per-scenario evaluation budgets (0.25–60 s).

**GPU missing**: No trajectory interpolation. No multi-scenario evaluation.
Single fixed target force passed at init time.

**Data needed**: Pre-interpolated target force arrays of shape
`(total_steps,)` per scenario, computed on CPU before JIT. Multiple
scenarios → multiple scan runs or concatenated arrays.

### GAP 3 — Fitness Metric Completeness (HIGH)

**Impact**: GPU fitness uses 3 of 7 CPU metrics. Missing metrics change
the fitness landscape and prevent parameter transfer.

| Metric | CPU | GPU |
|--------|-----|-----|
| `mean_abs_error` | ✅ | ✅ |
| `mean_abs_ideal_input_gap` | ✅ | ❌ |
| `mean_overshoot` | ✅ | ✅ |
| `std_abs_error` | ✅ | ❌ |
| `mean_abs_command` | ✅ | ✅ |
| `mean_controller_compute_ms` | ✅ | ❌ (set to 0.0) |
| `mean_abs_consecutive_diff` | ✅ | ❌ |

**`ideal_input_gap`**: abs(ideal_force - sensed_force). Requires tracking
both ideal and sensor-processed readings in the scan loop.

**`std_abs_error`**: Standard deviation of force errors. Requires either
online Welford accumulation or post-hoc computation from the error buffer.

**`mean_abs_consecutive_diff`**: mean(abs(diff(errors))). Requires
tracking previous-step error in carry state.

### GAP 4 — MPC Constraint and Contact Mode Parity (HIGH)

**Impact**: GPU MPC uses simplified box-constrained QP. CPU MPC has
physical constraints that prevent unsafe behavior.

**CPU has, GPU missing**:
1. **Anti-slip force minimum**: `F_pred[k+1] >= f_req[k]` where
   `f_req = (m * g) / (2 * μ) * safety_margin`. Prevents dropping the
   object during force control.
2. **Cumulative output bounds**: Sum of all dU must keep total output in
   `[-output_limit, output_limit]`. GPU only bounds individual dU.
3. **Soft contact mode detection**: Hysteresis state machine on force
   rise-rate that switches observer gains between rigid (fast) and soft
   (conservative). GPU uses fixed gains.
4. **DT-scaled observer gains**: CPU converts discrete gains to preserve
   continuous-time poles: `g_eff = 1 - (1-g_nom)^(dt/dt_nom)`. GPU uses
   raw gains directly.

### GAP 5 — Candidate Parameter Application (HIGH)

**Impact**: GPU only reads PID/MPC gains from candidates. CPU applies
the full candidate config including controller type, input filters,
sensor parameters, and force intent settings.

**CPU applies from candidate** (workers.py, orchestration.py):
- `controller_type` → PID or MPC switch
- `pid_kp`, `pid_ki`, `pid_kd` → PID gains
- `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`, `mpc_horizon` → MPC params
- `pre_contact_velocity_scale` → force intent config
- `controller_sampling_rate_hz` → sub-stepping rate (20–120 Hz)
- `controller_input_filter_method` → "lpf", "abg", "robust_lpf"
- `controller_input_filter_alpha/beta/gamma` → filter coefficients
- `family` → sensor model switch (IDEAL/P1/N1/A2)
- `sensor_group` → which physical sensors to use
- Material properties → tip and object Young/damping/Poisson

**GPU applies**: Controller gains only. No input filter, no sensor
family per candidate, no sampling rate, no material variation, no
force intent tuning.

### GAP 6 — Controller Input Filtering (MEDIUM)

**Impact**: CPU applies configurable input filters before measurements
reach the controller. GPU has hardcoded filter coefficients inside
PID (α=0.8) and MPC (no explicit input filter).

**CPU input filters** (3 methods):
- **LPF**: `y = α * x + (1-α) * y_prev` (default PID α=0.2)
- **ABG** (alpha-beta-gamma): 3-param predictive filter (default MPC
  α=0.8, β=0.18, γ=0.02)
- **robust_LPF**: LPF with outlier rejection

**GPU**: PID's internal measurement LPF uses hardcoded α=0.8 (reversed
from CPU default 0.2). MPC has no input filter at all.

### GAP 7 — Sensor Sign Convention (LOW)

**Impact**: CPU infers per-sensor force sign from XML geometry.  GPU
ignores sign conventions entirely. This matters when the simulator
outputs negative forces for closing grippers.

**CPU** (`sign_inference.py`): Reads XML custom numerics or infers from
distal link geometry direction. Returns ±1 multiplier per sensor.

### GAP 8 — N1 Multi-Channel Aggregation (LOW)

**Impact**: N1 sensors can have multiple channels with aggregation
rules (1-ch: passthrough, 2-ch: adaptive blend, 3+ch: robust blend).
GPU processes single-channel only.

**Note**: Most optimization configs use single-channel N1, so this
is low priority but should be documented.

## File-Level Change Map

| Action | File | Estimated Lines |
|--------|------|-----------------|
| CREATE | `gpu/force_intent_jax.py` | ~200 |
| CREATE | `gpu/scenario_jax.py` | ~80 |
| CREATE | `gpu/input_filter_jax.py` | ~60 |
| MODIFY | `gpu/evaluator.py` | +150 |
| MODIFY | `gpu/mpc_jax.py` | +80 |
| MODIFY | `gpu/pid_jax.py` | +20 |
| MODIFY | `gpu/batching.py` | +50 |
| CREATE | `tests/test_gpu_force_intent.py` | ~150 |
| CREATE | `tests/test_gpu_scenario_replay.py` | ~100 |
| MODIFY | `tests/test_gpu_batch_evaluator.py` | +100 |

**Estimated total: ~990 new/modified lines**

## Dependency Order

```
Prompt 1 (Force Intent) ← no deps
Prompt 2 (Scenario Replay) ← no deps
Prompt 3 (Fitness Metrics) ← depends on Prompt 2 (needs ideal_input_gap from sensor pipeline)
Prompt 4 (MPC Constraints) ← no deps
Prompt 5 (Candidate Params) ← depends on Prompts 1, 2, 4 (applies all subsystems)
Prompt 6 (Validation Tests) ← depends on all above
```

**Recommended execution**: Prompts 1, 2, 4 in parallel → Prompt 3 → Prompt 5 → Prompt 6.

## Key Reference Files (Read Before Implementing)

| File | Why |
|------|-----|
| `src/robot_grasp/robotics/control/force_intent.py` | Complete force intent policy |
| `src/robot_grasp/robotics/control/defaults.py` | All 22 force intent defaults + controller bounds |
| `src/robot_grasp/robotics/control/pid.py:84-167` | PID update with phase dispatch |
| `src/robot_grasp/robotics/control/mpc.py:670-923` | MPC update with phase dispatch + observer |
| `src/robot_grasp/config/scenarios/loader.py` | Scenario loading and interpolation |
| `src/robot_grasp/optimization/core/fitness.py:90-156` | Complete fitness scoring |
| `src/robot_grasp/ui/dashboard/analysis/workers.py:400-474` | CPU worker evaluation |
| `src/robot_grasp/ui/dashboard/analysis/orchestration.py:1079-1294` | CPU candidate evaluation metrics |
| `CLAUDE.md` | Behavioral directives and test commands |

## Invariants (From CLAUDE.md)

- Do NOT reduce sensing or control realism for speed gains.
- Do NOT catch bare `Exception` — catch narrowest applicable types.
- Do NOT let any single source file grow past 1,000 lines.
- All functions must be pure and JIT-compatible (no side effects in JAX code).
- Use `log_event()` from `robot_grasp.config.runtime_logging`, not `print()`.
- SharedState modifications require lock protection.

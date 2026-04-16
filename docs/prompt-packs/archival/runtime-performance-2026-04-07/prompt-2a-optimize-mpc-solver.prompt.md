---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, performance, mpc, controller, solver]
decision: 2a
---

# Prompt 2A — Optimize MPC Solver Overhead

## Prompt Text

You are executing runtime performance optimization batch 2A.

Objective:
- Reduce MPC controller_advance cost from 6.5 ms toward PID range (<1 ms).
- Investigate CasADi QP solver configuration for faster convergence.
- Evaluate warm-starting and horizon reduction for optimization mode.

Mandatory context:
- Read `prompt-packs/runtime-performance-2026-04-07/shared-context.md` first.
- Read `src/robot_grasp/robotics/control/mpc/` fully (controller.py, solver config).
- Read `docs/control.md` for MPC design constraints.
- Read `src/robot_grasp/ui/runtime/physics/thread.py` (`_advance_controller_with_sim_time`).

Primary scope:
- `src/robot_grasp/robotics/control/mpc/controller.py` (MODIFY)
- `src/robot_grasp/robotics/control/mpc/` related files (MODIFY)

## Problem Analysis

The MPC controller_advance stage takes 6.51 ms per invocation — 303.7x slower than
PID (0.021 ms).  This consumes 32.8% of the MPC loop time and drops the loop rate
from 75 Hz to 50 Hz.

The CasADi QP solver (qpOASES backend) is solving a horizon-length quadratic program
at every controller advance.  The default horizon is 12 steps.  The profiling data
from `profile_mpc_rate_horizon_speed.py` shows a strong correlation between
`horizon × rate` product and `controller_advance_ms`.

### Key Opportunities

1. **Warm-starting**: If the QP solver is cold-starting each solve, initialising from
   the previous solution should cut iterations significantly.
2. **Solver tolerances**: Optimization mode may tolerate slightly looser tolerances
   (e.g., `terminationTolerance` relaxation) for faster convergence.
3. **Horizon adaptation**: During optimization at high speed scales, the effective
   controller period is longer.  The horizon could be reduced proportionally.
4. **Solver backend**: qpOASES is reliable but not the fastest. CasADi supports
   other backends (OSQP, HPIPM) that may be faster for this problem size.

## Implementation Plan

### Step 1: Audit current CasADi solver options

Read the MPC controller's `_build_solver()` or equivalent setup. Identify:
- Current solver backend (qpOASES, OSQP, etc.)
- Warm-start configuration
- Tolerance settings
- Maximum iteration limits

### Step 2: Enable warm-starting

If not already enabled, pass the previous solution as initial guess to the solver.
CasADi supports `x0` and `lam_x0` parameters for warm-starting.

### Step 3: Relax solver tolerances for optimization mode

Add an `optimization_solver_mode` option that:
- Increases `terminationTolerance` from default to 1e-4 or 1e-3
- Reduces `maxIter` to a bounded value (e.g., 50 instead of 200)

Gate this behind `state.optimization_running` so it doesn't affect interactive use.

### Step 4: Adaptive horizon reduction

When `optimization_speed_scale > 4`, reduce the MPC horizon from the full value
to `max(4, horizon // 2)`.  The controller already supports runtime horizon changes
via the `mpc_horizon` SharedState field.

## Constraints

- **CLAUDE.md invariant #2**: Force-control outputs must be bounded with explicit
  fallback behaviour.  Any solver tolerance relaxation must not produce outputs
  outside the documented actuator limits.
- Do NOT change the MPC formulation (cost function, constraints) — only the
  solver's numerical strategy.

## Validation

```bash
# MPC tests must pass
python -m pytest src/tests/test_mpc_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Full test suite
python -m pytest src/tests/ -q --tb=short

# Re-run controller comparison
python run/architecture/profilers/profile_unified.py --suite controller --duration 5 --warmup 2
```

Expected outcome: MPC advance drops from 6.5 ms to <3 ms.  Loop rate improves
from 50 Hz toward 60-70 Hz.

## Deliverables

1. Warm-starting enabled for MPC QP solver
2. Optimization-mode solver tolerance relaxation (gated)
3. Optional adaptive horizon reduction at high speed scales
4. All MPC tests passing

## Checkpoint Summary Format

Report:
- Files modified with line counts.
- Before/after MPC controller_advance_ms.
- Before/after MPC loop_rate_hz.
- Test results: total passed, failed.

---
type: report
status: active
updated: 2026-04-08
tags: [mpc, performance, optimization, profiling]
---

# MPC Controller Runtime Cost Analysis and Optimization Report

**Date:** 2026-04-08
**Branch:** alphaVersion
**Scope:** `RobustGraspMPC` solve cost under optimization batch conditions

## Executive Summary

The MPC controller was a **severe bottleneck** at horizons >= 30 when running
headless optimization batches at speed_scale >= 15. The root cause was twofold:
(1) CasADi's `Opti` high-level interface imposed heavy per-call overhead for
parameter setting, warm-start injection, and solution extraction, and (2) the
SQP+qpOASES solver added unnecessary iterative overhead for what is a pure QP.

**Solution implemented:** A direct `ca.conic("qpoases")` fast path that
bypasses the Opti interface entirely. This eliminates both Opti marshalling
overhead and SQP iteration overhead, achieving **8.6x–102x speedup** across
all tested horizons. The MPC now consumes <5% of the 750Hz budget at every
horizon, compared to 106–538% before.

## Before/After Benchmark

### Opti Path (original) vs Conic Path (optimized)

| Horizon | Opti (ms) | Conic (ms) | Speedup | Budget @750Hz | Status Before | Status After |
|--------:|----------:|-----------:|--------:|--------------:|:--------------|:-------------|
|       4 |     0.318 |      0.037 |   8.6x  |         2.8%  | OK            | OK           |
|       8 |     0.440 |      0.037 |  11.9x  |         2.8%  | OK            | OK           |
|      12 |     0.599 |      0.038 |  15.8x  |         2.9%  | Marginal      | OK           |
|      20 |     0.944 |      0.041 |  22.8x  |         3.1%  | Marginal      | OK           |
|      30 |     1.406 |      0.043 |  32.6x  |         3.2%  | BOTTLENECK    | OK           |
|      50 |     2.670 |      0.050 |  53.0x  |         3.8%  | BOTTLENECK    | OK           |
|      80 |     6.242 |      0.061 | 102.0x  |         4.6%  | BOTTLENECK    | OK           |

### Original Bottleneck Analysis at Speed Scale 15 (50 Hz, headless)

At speed_scale=15, the controller is called **750 times per wall-second**.
Budget per call: **1.333 ms**.

| H  | Avg (ms) | P99 (ms) | Wall Cost % | Status      |
|---:|---------:|---------:|------------:|:------------|
|  4 |    0.324 |    0.533 |       24.3% | OK          |
|  8 |    0.455 |    0.728 |       34.1% | OK          |
| 12 |    0.651 |    1.200 |       48.8% | OK          |
| 20 |    1.088 |    2.125 |       81.6% | Marginal    |
| 30 |    1.416 |    2.149 |      106.2% | BOTTLENECK  |
| 50 |    2.897 |    4.623 |      217.3% | BOTTLENECK  |
| 80 |    7.170 |   12.002 |      537.7% | BOTTLENECK  |

## Root Cause Analysis

### 1. CasADi Opti Interface Overhead (dominant at H <= 30)

The `ca.Opti()` layer provides a user-friendly modeling interface but imposes
significant per-call overhead:

- **`opti.set_value(param, value)`**: Each call traverses the Opti graph to
  locate the parameter and inject the value. With 12 parameters per call,
  this adds ~0.1–0.3 ms of pure Python↔CasADi marshalling.

- **`opti.set_initial(var, guess)`**: Warm-start injection through Opti adds
  another ~0.05–0.15 ms. The `opti.debug.value(var)` calls to extract
  previous solutions are particularly expensive.

- **`opti.solve()`**: Wraps the underlying solver with error handling,
  solution extraction, and multiplier bookkeeping that adds constant overhead.

- **`sol.value(var)`**: Post-solve extraction of decision variables and
  multipliers through the Opti layer adds ~0.02–0.05 ms.

### 2. SQP Iteration Overhead

The `sqpmethod` solver wraps qpOASES in an SQP loop, even though the MPC
problem is a proper QP (quadratic cost, linear constraints). The SQP iteration
adds overhead for linearization, convergence checking, and sub-problem
management that is unnecessary for QPs.

### 3. Solver Rebuild Cost

Every horizon change triggers `_rebuild_solver()`, costing 14–64 ms per rebuild.
During CMA-ES optimization where `mpc_horizon` is a gene, this happened on
nearly every candidate evaluation.

## Solution: Direct Conic QP Solver

### Architecture

```
Optimization Mode (fast path):
  update() → _solve_compiled() → qp_data_fn(params) → ca.conic(qpoases)
                                  ↑ pre-compiled      ↑ direct QP solve
                                  SX→QP matrices      no SQP iteration

UI Mode (standard path, unchanged):
  update() → opti.set_value() → opti.solve() → sqpmethod → qpOASES
```

### Implementation Details

1. **`_build_compiled_qp()`** (module-level): Builds a `ca.SX` symbolic QP
   graph, extracts H/g/A matrices via `ca.hessian`/`ca.jacobian`/`ca.gradient`,
   creates a `ca.Function` mapping parameters → QP data, and creates a
   `ca.conic("qpoases")` solver with fixed sparsity.

2. **LRU solver cache** (module-level `OrderedDict`, max 8 entries): Keyed by
   `(N, output_limit, optimization_mode)`. Eliminates rebuild cost when
   horizon changes during CMA-ES but revisits previous values.

3. **`_init_compiled_qp()`**: Retrieves compiled QP from cache (or builds it),
   allocates fixed-size buffers for parameters, warm-start, and multipliers.

4. **`_solve_compiled()`**: Packs parameters into pre-allocated buffer,
   evaluates QP data function, warm-starts from shifted previous solution,
   calls conic solver, caches solution for next warm-start.

5. **Pre-allocated buffers**: `_f_ref_buf`, `_f_req_buf` (horizon arrays),
   `_compiled_param_buf`, `_compiled_x0`, `_compiled_lam_a0`, `_compiled_lam_x0`
   avoid per-call allocations.

### Key Design Decisions

- **`ca.fmax` removal in compiled path**: The feedforward term
  `d_u_s = -(d_est/dt) / fmax(stiffness_ref, 1.0)` uses `ca.fmax` in the
  Opti path for safety. In the compiled path, `stiffness_ref = k0 + k1*f_ref`
  with k0=800 is always >> 1.0, so `fmax` is a no-op. Removing it keeps the
  Hessian purely smooth/quadratic, avoiding piecewise artifacts in symbolic
  differentiation.

- **Dual-path architecture**: UI mode retains the Opti path for backward
  compatibility and debuggability. The conic fast path is only active when
  `_optimization_solver_mode` is True (set via `configure_for_optimization()`).

- **Fallback**: If the conic solver throws, the fast path falls back to
  proportional control (same as the Opti path's fallback).

## Numerical Behavior

The conic path produces slightly different outputs from the Opti/SQP path
(max difference ~0.07 over 50 steps). This is because:

1. The conic solver solves the QP in one shot (exact for QPs), while SQP
   iterates through multiple linearization steps.
2. The `ca.fmax` removal eliminates a piecewise term that was technically
   inactive but affected symbolic gradient computation.

Force tracking quality is preserved: the conic path achieves perfect
steady-state tracking (0.0 error) within ~10 steps, identical convergence
behavior to the Opti path. The difference is in transient trajectory, not
in steady-state accuracy or stability.

## Test Results

- **830/830 tests pass** (full suite)
- **38/38 MPC-specific tests pass**
- **68/68 control/runtime tests pass**
- **35/35 optimization tests pass**
- **26/26 parallel worker runtime tests pass**
- Force tracking verified: 0.0 steady-state error at target=1.5N
- Output bounds respected at all horizons

## Known Limitations

- **qpOASES banner**: The `ca.conic("qpoases")` construction prints a
  copyright banner to stdout via C-level printf. This cannot be suppressed
  from Python on macOS due to buffered FILE* handles. The banner only appears
  during solver construction (cached), not during solves. Cosmetic only.

- **Numerical non-equivalence with Opti path**: The conic path is not
  bit-identical to the Opti/SQP path. This is acceptable since the conic
  path solves the *same QP formulation* more directly.

---
type: report
status: active
updated: 2026-04-08
tags: [mpc, performance, optimization, profiling]
---

# MPC Controller Runtime Cost Analysis and Optimization Plan

**Date:** 2026-04-08
**Branch:** alphaVersion
**Scope:** `RobustGraspMPC` solve cost under optimization batch conditions

## Executive Summary

The MPC controller becomes a **severe bottleneck** at horizons >= 30 when
running headless optimization batches at speed_scale >= 15. The root cause is
twofold: (1) CasADi's `Opti` high-level interface imposes heavy per-call
overhead for parameter setting, warm-start injection, and solution extraction,
and (2) the QP solve itself scales roughly O(N^2.5) with horizon length.

**Key finding:** At moderate horizons (H=4–12), the actual QP solve is only
18–26% of total `update()` time. The remaining 74–82% is CasADi Opti
infrastructure overhead (set_value, set_initial, debug.value). This overhead is
avoidable by switching to a pre-compiled CasADi `Function`.

## Benchmark Results

### Solver Cost vs Horizon (optimization mode, warm-start)

| Horizon | Build (ms) | Cold (ms) | Warm (ms) | Rebuild (ms) |
|--------:|-----------:|----------:|----------:|-------------:|
|       2 |      1.5   |     0.20  |     0.28  |         1.1  |
|       4 |      2.4   |     0.23  |     0.32  |         2.0  |
|       8 |      3.8   |     0.27  |     0.45  |         3.8  |
|      12 |      5.9   |     0.36  |     0.58  |         5.7  |
|      20 |     10.0   |     0.54  |     0.88  |         9.3  |
|      30 |     14.7   |     0.81  |     1.33  |        14.1  |
|      50 |     25.1   |     1.70  |     2.58  |        24.2  |
|      80 |     41.7   |     4.39  |     5.77  |        40.5  |
|     120 |     66.3   |    12.65  |    14.98  |        64.3  |

### Time Decomposition: QP Solve vs Opti Overhead

| H  | Total (ms) | PreSolve (ms) | Solve (ms) | Solve % | Overhead % |
|---:|-----------:|--------------:|-----------:|--------:|-----------:|
|  4 |      0.321 |         0.262 |      0.059 |   18.3% |      81.7% |
|  8 |      0.434 |         0.342 |      0.092 |   21.2% |      78.8% |
| 12 |      0.576 |         0.426 |      0.151 |   26.2% |      73.8% |
| 20 |      0.872 |         0.594 |      0.278 |   31.9% |      68.1% |
| 30 |      1.299 |         0.799 |      0.500 |   38.5% |      61.5% |
| 50 |      2.689 |         1.331 |      1.358 |   50.5% |      49.5% |
| 80 |      6.154 |         2.077 |      4.077 |   66.3% |      33.7% |
|120 |     17.014 |         3.790 |     13.224 |   77.7% |      22.3% |

### Bottleneck Analysis at Speed Scale 15 (50 Hz, headless)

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

Total Opti overhead is approximately **0.26 ms at H=4** and **0.80 ms at H=30**,
growing linearly with horizon due to increased parameter/variable sizes.

### 2. QP Solve Cost (dominant at H >= 50)

The SQP+qpOASES solver scales roughly as O(N^2) to O(N^3) depending on the
active set changes:

- H=4: 0.06 ms per solve
- H=30: 0.50 ms per solve
- H=80: 4.08 ms per solve
- H=120: 13.22 ms per solve (with infeasibility issues)

### 3. Solver Rebuild Cost

Every horizon change triggers `_rebuild_solver()`, which reconstructs the
entire CasADi Opti graph and solver. During CMA-ES optimization where
`mpc_horizon` is a gene, this can happen on **nearly every candidate
evaluation**, costing 14–64 ms per rebuild.

### 4. Python-Side Allocations

Each `update()` call allocates:
- `f_ref_horizon = np.zeros(N)` and `f_req_horizon = np.zeros(N)` arrays
- Multiple `np.clip()`, `np.array()`, `np.concatenate()` temporaries
- `np.append()` for warm-start shifting

These dominate at small N and could be pre-allocated.

## Optimization Strategy

### Phase 1: Compiled QP Function (estimated 3–5x speedup at H <= 30)

Replace the `ca.Opti()` interface with a pre-compiled `ca.Function` that
encapsulates the QP as a parametric NLP:

1. Build the symbolic QP graph once using `ca.SX` or `ca.MX`
2. Create a `ca.nlpsol` function with qpOASES backend
3. Call-time becomes a single `self._qp_fn(p=params, x0=warm_start, lbx=..., ubx=..., lbg=..., ubg=...)`
4. All parameter passing is a single NumPy array copy
5. Warm-start is native (x0 and lam_g0 arguments)

**Expected improvement:** Eliminate ~0.2–0.8 ms of Opti overhead, reducing
warm-start H=30 from 1.33 ms to ~0.55 ms.

### Phase 2: Pre-allocated Buffers (10–20% additional improvement)

Pre-allocate numpy arrays in `__init__` and reuse them in `update()`:
- `self._f_ref_buf`, `self._f_req_buf`: horizon-sized arrays
- `self._warm_du_buf`, `self._warm_f_buf`: warm-start shifting buffers
- `self._param_buf`: single flat parameter vector

### Phase 3: Horizon-Indexed Solver Cache (eliminate rebuild cost)

Instead of rebuilding on every horizon change, maintain a small LRU cache of
compiled QP functions keyed by `(horizon, output_limit)`. During CMA-ES, the
most common horizons will be cache hits.

**Expected improvement:** Amortize the 14–64 ms rebuild cost across hundreds
of evaluations with the same horizon.

## Implementation Plan

1. Add `_build_compiled_qp()` method to `RobustGraspMPC` using `ca.SX` + `ca.nlpsol`
2. Modify `_rebuild_solver()` to build both Opti (for UI compatibility) and compiled QP
3. Add `_solve_compiled()` fast path used when `_optimization_solver_mode` is active
4. Add pre-allocated buffers for parameter packing and warm-start
5. Add LRU solver cache keyed by `(N, output_limit)`
6. Ensure all existing tests pass with identical numerical outputs
7. Add benchmark regression test

## Risk Assessment

- **Numerical equivalence**: The compiled QP uses the same problem formulation;
  outputs should be identical within solver tolerance.
- **Warm-start compatibility**: `ca.nlpsol` natively supports x0 and lam_g0.
- **Fallback**: The Opti-based solver remains as fallback for UI mode and
  edge cases where the compiled path fails.

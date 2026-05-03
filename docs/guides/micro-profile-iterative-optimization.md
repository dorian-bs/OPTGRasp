---
type: guide
status: active
updated: 2026-05-03
tags: [performance, profiling, optimization, agent-workflow]
---

> **Nav:** [Home](../index.md) / [Guides](.)
>
> **Micro-Profile & Iterative Optimization** | [Force-Response Validation](force-response-validation.md) | [Optimization Engine](../design/optimization-engine.md) | [Test Commands](../testing/test-commands.md)

# Micro-Profile & Iterative Optimization

Reusable workflow and prompt for performance work on a known hot path.

Use this page when you already know which function or module is too slow and
you want a disciplined, measurement-first optimization loop. The core rule is
simple: baseline first, then one change at a time, then re-measure.

## When To Use It

- You have identified a specific slow path in runtime, optimization, or
   validation code.
- You want an agent or contributor to optimize without batching speculative
   changes.
- You need before and after measurements that survive code review.

## How To Use This Page

1. Identify the target function or module.
2. Provide the prompt below to the agent together with the target path.
3. Require focused tests and profiling after every single change.
4. Keep the final report with the benchmark deltas so future regressions have a
    baseline.

> Give this prompt to an agent along with the target function/module to optimize.

---

## Prompt

You are tasked with micro-profiling and iteratively optimizing the performance of a specific code path. Follow this exact methodology — do not skip steps or batch multiple changes.

### Phase 1: Baseline Measurement

1. **Read the target code** end-to-end. Identify the hot path — the code that runs on every tick/call in the critical loop.
2. **Build a micro-profiler script** that:
   - Instantiates the target in a realistic state (warm caches, representative inputs).
   - Runs 50+ warm-up iterations to eliminate cold-start effects.
   - Times the **full function** over 2000+ iterations using `time.perf_counter()`.
   - Then instruments **each sub-operation individually** (each section between two timers), collecting per-operation mean, std, and share of total.
   - Groups results into "core work" (irreducible C/C++ calls) vs "Python overhead" (everything else).
3. **Run the micro-profiler** and record the baseline. Print a sorted table of operations by mean time.
4. **Run a batch integration benchmark** if applicable (the function running inside the real system at scale) to capture the baseline systemic metric (e.g. stage share %, effective throughput).

### Phase 2: Identify Optimization Candidates

From the micro-profile, rank operations by time spent. For each, classify:

- **Irreducible core**: C/C++ library calls, solver internals — cannot optimize from Python. Label these "optimal" and move on.
- **Conversion overhead**: Data format conversions (e.g. `np.asarray(x).flatten()`, `float(np_scalar)`, serialization). These are prime targets — look for faster APIs that skip intermediate allocations.
- **Scalar numpy anti-pattern**: `np.clip`, `np.log10`, `np.abs` called on Python scalars. Replace with `min/max`, `math.log10`, `abs`.
- **Redundant computation**: Values recomputed every tick that don't change (or change rarely). Cache them.
- **Allocation overhead**: `.copy()`, `.flatten()`, temporary arrays created and discarded each tick. Eliminate or pre-allocate.
- **Vectorization opportunity**: Python loops over small arrays that can use numpy ops.

### Phase 3: Iterative Optimization

For **each** optimization candidate, in order of largest time savings:

1. **Apply ONE change** to the production code.
2. **Run the unit tests** to verify correctness. If tests fail, revert and move on.
3. **Run the micro-profiler** to measure the per-operation impact. Record before/after for the changed operation.
4. **Run the batch integration benchmark** to verify no systemic regression. If the systemic metric regresses by more than 2%, **revert the change** and investigate why before proceeding.
5. **Only then** move to the next optimization.

Never apply multiple changes between measurements. Never assume a change is beneficial without measuring. Changes that are neutral in micro-profile but cause batch regression must be reverted — the interaction with the full system matters more than isolated timings.

### Phase 4: Regression Isolation

If a change causes a batch regression despite looking good in micro-profile:

1. Revert to the last known-good state.
2. Re-run the batch benchmark to confirm the regression is gone (rules out thermal/ordering effects).
3. Re-apply the change in isolation and benchmark again.
4. If the regression reproduces, the change interacts badly with the system — discard it permanently.

If the batch regression appears inconsistent:

1. Run the baseline benchmark 2-3 times to establish variance bounds.
2. Only flag regressions that exceed 2x the observed variance.

### Phase 5: Final Report

Produce a summary table with:

| Operation | Before (us) | After (us) | Speedup | Change Description |
|---|---|---|---|---|

And a systemic summary:

| Metric | Baseline | Optimized | Delta |
|---|---|---|---|

Classify the final state of each operation as:
- **Optimized**: Changed and verified faster.
- **Optimal**: Already at the floor (C++ core, minimal Python).
- **Reverted**: Attempted but caused regression.
- **Skipped**: Too small to matter (<1% of total).

### Rules

- **Measure first, optimize second.** Never guess which operation is slow.
- **One change at a time.** Batched changes hide interactions.
- **Revert on regression.** A clever optimization that hurts the system is not an optimization.
- **Respect the test suite.** All existing tests must pass after every change.
- **Don't change behavior.** The output of the function must remain identical for the same inputs. Only the speed should change.
- **Know when to stop.** When the Python overhead is <30% of total time and the remaining operations are each <3% of total, you've hit diminishing returns. Report and stop.
- **Avoid these traps:**
  - `np.clip`, `np.log10`, `np.abs` on scalars — always use Python builtins
  - `np.asarray(casadi_dm).flatten()` — use `.elements()` or `.full()` instead
  - `.copy()` for shift operations on small arrays — check if in-place works without aliasing issues
  - Caching that changes initialization order — can cause subtle regressions in multi-process setups
  - Conditional compilation/rebuild skipping — may cause stale state in lifecycle-managed objects

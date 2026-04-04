---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, parallel, batch-sizing, correctness]
decision: 1A
---

# Prompt 1A - Batch Sizing Fix And Worker Restriction Removal

## Prompt Text

You are executing OPT parallel optimization overhaul batch 1A.

Objective:
- Fix the correctness bug where partial final batches are silently dropped when `parallel_workers` does not evenly divide `population_size`.
- Remove the factor-only worker restriction so any worker count in `[1, population_size]` is valid.
- This is a P0 correctness fix — candidates are being silently skipped.

Mandatory context:
- Read docs/reference/20_programs/parallel-optimization-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/parallel_optimization_audit_2026_04_05.md for exact line references.

Primary scope:
- src/robot_grasp/ui/dashboard/analysis/optimization.py

Specific targets:
- `_optimization_parallel_worker_factors()` at L499-501
- `_normalize_optimization_parallel_workers()` at L503-522
- `_sync_optimization_parallel_workers_ui()` at L524-547
- Batch loop at L2546-2560: `total_batches = int(max(1, len(population) // batch_size))`
- Batch slicing at L2553-2556

## Bug Analysis

### Current behavior (buggy)

```python
# L2547: integer division drops remainder
total_batches = int(max(1, len(population) // batch_size))

# L2553-2556: slice misses trailing candidates
start = int(batch_idx * batch_size)
stop = int(start + batch_size)
batch_candidates = [dict(c) for c in list(population[start:stop])]
```

Example: `pop_size=10, workers=3` → `batch_size=3, total_batches=3` → evaluates indices 0-8, **silently drops candidate at index 9**.

This is masked by the factor-only restriction at L499-501 which ensures workers always divide population. But the restriction itself hurts CPU utilization (for `pop_size=7`, only 1 or 7 workers allowed).

### Required fix

```python
import math

total_batches = int(max(1, math.ceil(len(population) / batch_size)))
```

The slice `population[start:stop]` is already safe because Python slicing is bounds-safe — it returns fewer items when `stop > len(population)`.

Rules:
1. This is an intentional behavior change: previously unreachable candidates are now evaluated.
2. Keep the batch dispatch structure (submit then collect) unchanged.
3. Remove the factor-only constraint from `_optimization_parallel_worker_factors` — return `list(range(1, pop + 1))`.
4. Update `_normalize_optimization_parallel_workers` to accept any value in `[1, pop_size]` without snapping to factors.
5. Update `_sync_optimization_parallel_workers_ui` to show all valid values in the DPG dropdown.
6. Headless runner at `src/robot_grasp/optimization/headless_runner.py` does not have its own batching — it calls `_run_optimization_worker` which contains the fix. Verify this.
7. Do not change any fitness computation, candidate generation, or evolution logic.

Implementation checklist:
1. Fix `total_batches` to use `math.ceil` (add `import math` if not present).
2. Replace `_optimization_parallel_worker_factors` to return `list(range(1, pop + 1))`.
3. Simplify `_normalize_optimization_parallel_workers` to clamp to `[1, pop_size]` without factor snapping.
4. Update `_sync_optimization_parallel_workers_ui` dropdown items accordingly.
5. Add/update tests in `src/tests/test_optimization_parallel_worker_runtime.py` covering:
   - `pop_size=7, workers=3` → all 7 candidates evaluated (3+3+1 batches)
   - `pop_size=10, workers=4` → all 10 candidates evaluated (3+3+3+1 batches)
   - `pop_size=6, workers=6` → all 6 candidates evaluated (1 batch)
   - Worker count normalization returns any value, not just factors

Validation commands:
```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py -q
python -m pytest src/tests/test_optimization_fitness_components.py src/tests/test_optimization_evolution_moving_average.py -q
```

Exit criteria:
1. `total_batches` uses ceiling division.
2. Factor-only restriction is removed from worker count normalization.
3. New tests prove partial batches are evaluated, not dropped.
4. Existing optimization tests pass.
5. Batch report documents this as intentional behavior change.

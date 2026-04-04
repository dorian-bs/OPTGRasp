---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, parallel, determinism, memory]
decision: 5A
---

# Prompt 5A - Determinism And Memory Bounds

## Prompt Text

You are executing OPT parallel optimization overhaul batch 5A.

Objective:
- Restore deterministic optimization behavior by seeding the RNG.
- Bound the `global_scored` accumulation to prevent unbounded memory growth.
- Reduce unnecessary dictionary copies on the hot path.
- This batch addresses P2 determinism and memory concerns.

Mandatory context:
- Read docs/reference/20_programs/parallel-optimization-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/parallel_optimization_audit_2026_04_05.md for exact line references.
- PRE-REQUISITE: Execute after Prompts 1A through 4A.

Primary scope:
- src/robot_grasp/ui/dashboard/analysis/optimization.py
- src/robot_grasp/optimization/headless_runner.py (verify headless uses same RNG pattern)

Specific targets:
- RNG creation at L2171: `rng = random.Random()`
- `global_scored` accumulation at L2492, L2650, L2717, L2819-2820
- Dictionary copy patterns throughout batch loop L2545-2700

## Problem Analysis

### 1. Non-reproducible optimization (L2171)

```python
rng = random.Random()  # NO SEED
```

The module intent states: *"Keep behavior deterministic for fixed inputs and fixed scenario state."* The unseeded RNG violates this invariant. Every optimization run produces different populations, different mutations, different elite selections.

### 2. Unbounded `global_scored` (L2492)

```python
global_scored = []
# ... every scored row appended across all generations
global_scored.append(row)  # L2650, L2717
```

For 100 generations × 20 population = 2000 entries, each containing a full candidate dict + metrics dict. Only `OPTIMIZATION_RESULT_TOP_K` are needed at the end (L2819-2820). The rest waste memory.

### 3. Redundant dictionary copies

Many `dict()` wraps on already-dict values on the hot path:
```python
row_candidate = dict(worker_row.get("candidate", {}) or dict(candidate))
row = {
    "candidate": row_candidate,  # already a dict
    ...
}
```

These are individually cheap but aggregate across thousands of candidates.

Rules:
1. Seeded RNG is an intentional behavior change — document that runs are now reproducible.
2. The seed should be configurable via the optimization preferences payload (add `optimization_seed`).
3. Default seed should be `None` meaning auto-seed from system entropy (backwards compatible).
4. When seed is explicitly set, log it via structured logging for reproducibility tracking.
5. For `global_scored`, use a bounded heap (heapq with max size `OPTIMIZATION_RESULT_TOP_K`) instead of an unbounded list.
6. Dictionary copy reduction is optional and should not change semantics.
7. Do not change fitness computation or evolution logic.

Implementation checklist:

### RNG Seeding
1. Add `optimization_seed` to `_optimization_preferences_payload()` with default `0` (0 means auto).
2. Add `DEFAULT_OPTIMIZATION_SEED = 0` to `ui_defaults`.
3. In `_run_optimization_worker`, seed the RNG:
   ```python
   seed = int(getattr(self, "optimization_seed", 0))
   if seed == 0:
       rng = random.Random()
   else:
       rng = random.Random(seed)
   ```
4. Log the effective seed in the optimization result payload under `run_config.seed`.
5. Pass the seed to CMA-ES `np_rng` creation for full reproducibility.

### Memory Bounds
1. Import `heapq`.
2. Replace `global_scored = []` with a bounded structure:
   ```python
   top_k = int(ui_defaults.OPTIMIZATION_RESULT_TOP_K)
   global_top_k = []  # min-heap of (fitness, insertion_order, row)
   global_insert_seq = 0
   ```
3. Replace `global_scored.append(row)` with:
   ```python
   fitness = float(row.get("fitness", float("-inf")))
   if len(global_top_k) < top_k:
       heapq.heappush(global_top_k, (fitness, global_insert_seq, row))
   elif fitness > global_top_k[0][0]:
       heapq.heapreplace(global_top_k, (fitness, global_insert_seq, row))
   global_insert_seq += 1
   ```
4. Replace `global_scored.sort(...)` and slicing at L2819-2820 with:
   ```python
   top_candidates = sorted(
       [item[2] for item in global_top_k],
       key=lambda r: float(r.get("fitness", float("-inf"))),
       reverse=True,
   )
   ```
5. Update the `evaluated_candidate_count` at L2960 to use an explicit counter instead of `len(global_scored)`:
   ```python
   total_evaluated_count += len(scored)  # per generation
   ```

### Dictionary Copy Reduction (optional)
1. Remove redundant `dict()` wraps where the source is already a freshly-created dict.
2. Keep defensive copies at process boundaries (IPC serialization).

Validation commands:
```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py -q
python -m pytest src/tests/test_optimization_fitness_components.py src/tests/test_optimization_evolution_moving_average.py src/tests/test_optimization_evolution_plot_data.py -q
```

Exit criteria:
1. RNG is seeded when `optimization_seed > 0`; auto-seeded when `optimization_seed == 0`.
2. Seed is logged in optimization result payload.
3. `global_scored` replaced with bounded top-K heap.
4. Memory usage is O(top_k) instead of O(total_candidates) for scored candidates.
5. `evaluated_candidate_count` uses explicit counter, not list length.
6. Existing tests pass.
7. Batch report documents determinism as intentional behavior change.

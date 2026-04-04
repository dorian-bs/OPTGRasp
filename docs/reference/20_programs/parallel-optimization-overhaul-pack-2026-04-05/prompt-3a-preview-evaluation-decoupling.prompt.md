---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, parallel, preview, throughput]
decision: 3A
---

# Prompt 3A - Preview Evaluation Decoupling

## Prompt Text

You are executing OPT parallel optimization overhaul batch 3A.

Objective:
- Fix the throughput bottleneck caused by synchronous preview evaluation blocking future collection.
- Make preview evaluation non-blocking so workers are not forced to idle while the main thread runs a preview.
- This is a P1 throughput fix — currently one CPU is wasted on a preview whose result is discarded.

Mandatory context:
- Read docs/reference/20_programs/parallel-optimization-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/parallel_optimization_audit_2026_04_05.md for exact line references.
- PRE-REQUISITE: Execute after Prompts 1A and 2A.

Primary scope:
- src/robot_grasp/ui/dashboard/analysis/optimization.py

Specific targets:
- `_parallel_preview_enabled()` at L1469-1475
- `_parallel_preview_should_run()` at L1477-1486
- Preview dispatch block at L2593-2605 (inside batch loop)
- Future collection at L2610-2660
- Preview wall-time accounting at L2496-2500

## Problem Analysis

### Current behavior (wasteful)

```
Timeline for one batch (N=4 workers, non-headless):
1. Submit 4 candidates to workers         [<1ms]
2. Run preview evaluation on main thread   [~5-8s]  ← BLOCKING
3. Collect future results from workers     [~0-3s]  ← Workers may already be done
```

The preview evaluation:
- Runs synchronously between submit and collect.
- Uses the main thread's PhysicsThread (shares CPU with N workers → N+1 CPU-bound tasks).
- Its fitness result is DISCARDED — never enters `scored` or `global_scored`.
- Always runs (`_parallel_preview_should_run` returns `True` unconditionally).
- If preview takes longer than workers, it becomes the bottleneck.

### Design options

Option A (recommended): **Run preview only if workers will take longer, and do it concurrently with future collection.**
- Submit futures, then start preview on main thread.
- Use `concurrent.futures.as_completed()` or interleave preview polling with future polling.
- If most futures complete before preview, the preview is adding value (keeps UI alive).
- If preview finishes first, start collecting futures immediately.

Option B: **Make preview a counted evaluation and remove one worker task.**
- Submit N-1 candidates to workers + 1 candidate is preview-evaluated.
- Preview result enters scored list like any worker result.
- Simpler but reduces parallel throughput.

Option C (simplest): **Throttle preview frequency instead of every batch.**
- Only run preview on first batch of each generation, or every K-th batch.
- Reduces waste without changing structure.

Rules:
1. This is an intentional behavior change: preview scheduling policy changes.
2. The preview must ONLY exist for non-headless mode. Headless must skip it. (Already true.)
3. Do not make the preview result count toward scored fitness — keep it display-only.
4. Do not change the preview candidate selection logic (first batch random, subsequent use previous best).
5. Do not change fitness computation, candidate generation, or evolution logic.
6. Keep preview wall-time accounting accurate regardless of option chosen.
7. If implementing Option A, use `concurrent.futures.wait(futures, timeout=poll_interval)` to interleave.

Implementation checklist (Option C — safest, recommended as first step):
1. Change `_parallel_preview_should_run(batch_index, total_batches)` to only return `True` for `batch_index == 0`:
   ```python
   @staticmethod
   def _parallel_preview_should_run(batch_index, total_batches):
       _ = total_batches
       return int(batch_index) == 0
   ```
2. This immediately cuts preview overhead from O(batches_per_gen) to O(1) per generation.
3. Update the preview accounting comments to reflect the policy change.
4. Add a test in `src/tests/test_optimization_parallel_worker_runtime.py` verifying preview policy:
   - `_parallel_preview_should_run(0, 4)` → `True`
   - `_parallel_preview_should_run(1, 4)` → `False`
   - `_parallel_preview_should_run(3, 4)` → `False`
5. If implementing Option A (advanced, optional follow-up):
   - Move preview execution AFTER future submission.
   - Use `concurrent.futures.wait(futures, timeout=preview_poll_s)` inside preview loop.
   - On each preview poll iteration, check if futures are done; if all done, break preview early.
   - Collect remaining futures after preview.

Validation commands:
```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py -q
python -m pytest src/tests/test_optimization_fitness_components.py -q
```

Exit criteria:
1. Preview evaluation runs at most once per generation (first batch only).
2. Preview policy test passes.
3. Existing optimization tests pass unchanged.
4. Batch report documents the throughput improvement rationale.
5. Optional: if Option A implemented, interleaved collection works and is documented.

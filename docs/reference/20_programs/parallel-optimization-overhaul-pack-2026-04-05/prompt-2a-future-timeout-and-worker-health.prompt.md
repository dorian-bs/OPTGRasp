---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, parallel, timeout, reliability]
decision: 2A
---

# Prompt 2A - Future Timeout And Worker Health Monitoring

## Prompt Text

You are executing OPT parallel optimization overhaul batch 2A.

Objective:
- Add a timeout to `future.result()` calls to prevent main-thread deadlocks when workers hang.
- Add worker error accounting so hung/crashed workers are observable.
- This is a P0 reliability fix — the UI can freeze permanently if a worker dies.

Mandatory context:
- Read docs/reference/20_programs/parallel-optimization-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/parallel_optimization_audit_2026_04_05.md for exact line references.
- PRE-REQUISITE: Execute after Prompt 1A (batch sizing fix).

Primary scope:
- src/robot_grasp/ui/dashboard/analysis/optimization.py

Specific targets:
- Future collection loop at L2610-2660 (inside batch dispatch)
- `_optimization_segment_wall_timeout_s()` at L1462-1466
- `_parallel_batch_worker_evaluate()` at L4121-4147

## Bug Analysis

### Current behavior (buggy)

```python
# L2614: INFINITE WAIT — no timeout parameter
worker_row = dict(future.result() or {})
```

If a worker process segfaults, hangs on MuJoCo, or enters an infinite loop in `_evaluate_candidate`, the coordinator blocks forever. The UI becomes unresponsive. Only OS-level kill recovers.

### Required fix

Compute a generous per-candidate wall timeout from the scenario budget and speed scale, then pass it to `future.result(timeout=...)`. On `TimeoutError`, treat the candidate as a worker error with `-inf` fitness.

Rules:
1. This is a non-behavioral change for healthy workers — timeout only triggers on pathological hangs.
2. The timeout must be generous enough to never fire on legitimate slow evaluations.
3. Use `_optimization_segment_wall_timeout_s` as the basis, plus a safety margin (e.g., 3x).
4. On `TimeoutError`, log a structured event and count it as `worker_error`.
5. Do not cancel other futures in the batch — let them complete naturally.
6. Do not change fitness computation, candidate generation, or evolution logic.
7. Import `concurrent.futures.TimeoutError` (or use `TimeoutError` builtin) for explicit handling.

Implementation checklist:
1. Before the batch loop, compute `worker_timeout_s` from `sum(scenario_budgets)` and `speed_scale`:
   ```python
   raw_timeout_s = self._optimization_segment_wall_timeout_s(
       sum(scenario_budgets), speed_scale
   )
   worker_timeout_s = float(max(30.0, raw_timeout_s * 3.0))
   ```
2. Where `scenario_budgets` is defined, save it for reuse (it's already computed at L1542 inside `_evaluate_candidate`, but the coordinator needs it at the generation level). Compute it once before the generation loop:
   ```python
   scenario_budgets = [self._scenario_eval_budget_s(s) for s in scenarios]
   total_budget_s = float(max(1e-3, sum(float(v) for v in scenario_budgets)))
   worker_timeout_s = float(max(30.0, self._optimization_segment_wall_timeout_s(total_budget_s, speed_scale) * 3.0))
   ```
3. Change `future.result()` to `future.result(timeout=worker_timeout_s)`.
4. Add `except TimeoutError` handling that produces a worker_error row.
5. Log timeout events via `log_event` with worker index, candidate summary, and timeout value.
6. Add a test in `src/tests/test_optimization_parallel_worker_runtime.py` verifying that `_optimization_segment_wall_timeout_s` produces a finite positive value for edge cases (speed_scale=0.25, speed_scale=15.0, duration=0.5, duration=60.0).

Validation commands:
```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py -q
python -m pytest src/tests/test_optimization_fitness_components.py src/tests/test_optimization_runtime_speed_scale.py -q
```

Exit criteria:
1. `future.result()` has a finite timeout at all call sites.
2. `TimeoutError` is caught and produces a worker error row with `-inf` fitness.
3. Timeout events are logged via structured logging.
4. Test validates timeout computation produces finite positive values for edge speed/duration combos.
5. Existing optimization tests pass unchanged.

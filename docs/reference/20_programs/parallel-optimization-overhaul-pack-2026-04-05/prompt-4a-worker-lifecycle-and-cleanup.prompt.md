---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, parallel, worker, lifecycle, cleanup]
decision: 4A
---

# Prompt 4A - Worker Lifecycle And Cleanup

## Prompt Text

You are executing OPT parallel optimization overhaul batch 4A.

Objective:
- Add proper worker process cleanup so MuJoCo environments and PhysicsThreads are gracefully shut down when the pool is destroyed.
- Prevent resource leaks from abrupt process termination.
- Add stop-signal capability so in-flight workers can exit early on optimization stop.
- This is a P1 resource safety fix.

Mandatory context:
- Read docs/reference/20_programs/parallel-optimization-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/parallel_optimization_audit_2026_04_05.md for exact line references.
- PRE-REQUISITE: Execute after Prompts 1A, 2A, and 3A.

Primary scope:
- src/robot_grasp/ui/dashboard/analysis/optimization.py
- src/robot_grasp/ui/runtime/physics/thread.py (read-only — understand PhysicsThread lifecycle)

Specific targets:
- `_parallel_batch_worker_init()` at L3932-4110
- `_PARALLEL_BATCH_WORKER_CONTEXT` global at L3887
- `_parallel_batch_worker_evaluate()` at L4121-4147
- Pool shutdown at L3015-3020 (`worker_pool.shutdown(wait=False, cancel_futures=True)`)
- `PhysicsThread.__init__` with `daemon=True` at thread.py L54

## Problem Analysis

### Current behavior (resource leak)

1. Each worker process creates a `PhysicsThread` (daemon thread) and `SharedState`.
2. `PhysicsThread` has no `stop()`, `close()`, or `__del__` method.
3. `ProcessPoolExecutor.shutdown(wait=False)` terminates processes immediately.
4. Daemon threads are killed mid-execution — MuJoCo model/data not freed.
5. No `atexit` handler registered in worker processes.
6. If worker pid is reused by OS, stale context references are undefined.

### Required fix

Add a `_parallel_batch_worker_shutdown()` function and register it via `atexit` in the worker initializer. The shutdown function should:
1. Signal the PhysicsThread to stop.
2. Free the MuJoCo environment resources.
3. Clear the global context.

Also change `shutdown(wait=False)` to `shutdown(wait=True, cancel_futures=True)` with a bounded timeout using a thread-wrapper pattern, so cleanup has a chance to run.

Rules:
1. This is a non-behavioral change — no fitness or candidate evaluation logic changes.
2. Do not add a `stop()` method to PhysicsThread if it already has one. If it doesn't, add a minimal stop-flag check.
3. The cleanup must be best-effort — never block indefinitely during shutdown.
4. Keep worker process isolation intact — each worker cleans up its own resources.
5. Do not add inter-process communication for stop signals (too complex for this batch).
6. Use `atexit.register` for cleanup rather than modifying PhysicsThread inheritance.

Implementation checklist:

1. Add a `_parallel_batch_worker_shutdown()` module-level function:
   ```python
   def _parallel_batch_worker_shutdown():
       global _PARALLEL_BATCH_WORKER_CONTEXT
       context = _PARALLEL_BATCH_WORKER_CONTEXT
       if context is None:
           return
       _PARALLEL_BATCH_WORKER_CONTEXT = None
       state = context.get("state")
       physics = context.get("physics")
       if state is not None:
           with state.lock:
               state.optimization_stop_requested = True
               state.mode = "pause"
       if physics is not None and physics.is_alive():
           physics.join(timeout=2.0)
   ```

2. In `_parallel_batch_worker_init()`, register cleanup:
   ```python
   import atexit
   atexit.register(_parallel_batch_worker_shutdown)
   ```

3. Verify PhysicsThread respects `optimization_stop_requested` or `mode == "pause"` in its main loop. Read `thread.py` `run()` method to confirm. If the loop doesn't check any stop condition, add a `_should_stop()` check that reads `state.optimization_stop_requested`.

4. Change the finally block shutdown:
   ```python
   finally:
       if worker_pool is not None:
           try:
               worker_pool.shutdown(wait=True, cancel_futures=True)
           except Exception:
               pass
   ```
   Note: `wait=True` with `cancel_futures=True` lets atexit run in workers.

5. Add a test verifying `_parallel_batch_worker_shutdown()` clears global context:
   ```python
   def test_worker_shutdown_clears_context(self):
       from robot_grasp.ui.dashboard.analysis.optimization import (
           _parallel_batch_worker_shutdown,
           _PARALLEL_BATCH_WORKER_CONTEXT,
       )
       # After shutdown, context should be None
   ```

Validation commands:
```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py -q
python -m pytest src/tests/test_optimization_fitness_components.py -q
```

Exit criteria:
1. `_parallel_batch_worker_shutdown()` exists and is registered via `atexit`.
2. Pool shutdown uses `wait=True` with `cancel_futures=True`.
3. Shutdown function clears global context and signals PhysicsThread.
4. Test validates shutdown clears context.
5. Existing optimization tests pass unchanged.

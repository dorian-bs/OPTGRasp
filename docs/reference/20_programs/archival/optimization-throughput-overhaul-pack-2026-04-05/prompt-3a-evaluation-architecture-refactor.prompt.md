---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, evaluation, polling, event-driven]
decision: 3A
---

# Prompt 3A — Evaluation Architecture: Polling → Event-Driven

## Prompt Text

You are executing OPT optimization throughput overhaul batch 3A.

Objective:
- Replace the sleep-based polling loop in `_evaluate_candidate()` with event-driven
  or inline fitness accumulation.
- Eliminate OS wake-up jitter and wasted sleep cycles during candidate evaluation.
- Estimated impact: 20-40% evaluation wall-time reduction per candidate.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.

Primary scope:
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` (`_evaluate_candidate`, ~L1545-1750)
- `src/robot_grasp/ui/runtime/physics/thread.py` (evaluation completion signaling)
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (step counting)

## Problem Analysis

### Current evaluation loop

`_evaluate_candidate()` runs the following pattern:

```python
poll_sleep_s = max(5e-4, 0.05 / speed_scale)  # 0.5-50ms depending on speed
while elapsed_sim < eval_duration:
    time.sleep(poll_sleep_s)
    elapsed_sim = state.sim_time - t0
    # accumulate fitness metrics from state
```

Problems:
1. **OS scheduler granularity**: `time.sleep(0.5ms)` actually sleeps 1-16ms on macOS
   (Darwin timer resolution). This is up to 32x longer than requested.
2. **Busy-wait overhead**: The loop checks SharedState sim_time each wake-up, acquiring
   a lock each time.
3. **Metric accumulation gap**: Fitness metrics (force tracking error, contact quality)
   are polled discretely rather than accumulated continuously, missing intermediate data.
4. **Speed-scale coupling**: Poll interval is coupled to speed scale inversely,
   causing unpredictable timing behavior at high scales.

### Polling arithmetic at x15 scale

- `poll_sleep_s = max(5e-4, 0.05/15) = max(5e-4, 3.3ms) = 3.3ms`
- Actual OS sleep: ~4-5ms (macOS)
- Sim rate: ~18 sim_s/wall_s → 0.072 sim_s per 4ms sleep
- Typical eval: 1.5 sim_s → ~20.8 wake-ups, each acquiring lock
- Total polling overhead: ~20 × 5ms = ~100ms per candidate
- At 80 candidates/generation: ~8s of pure sleep overhead per generation

## Implementation Plan

### Option A: Event-driven completion (recommended)

PhysicsThread posts a `threading.Event` when evaluation sim_time is reached:

```python
# In _evaluate_candidate:
eval_done = threading.Event()
state.set_eval_target(t0 + eval_duration, eval_done)
eval_done.wait(timeout=eval_duration / speed_scale * 2)  # generous timeout
metrics = state.get_eval_metrics()

# In PhysicsThread.run():
if self._eval_target is not None and sim_time >= self._eval_target:
    self._eval_event.set()
```

Advantages:
- Zero polling overhead.
- Immediate wake-up when target sim_time is reached.
- Event.wait() is efficient (kernel-level wait).

### Option B: Inline fitness accumulation

Move all fitness metric accumulation into PhysicsThread itself:

```python
# PhysicsThread accumulates per-step metrics into a ring buffer
# _evaluate_candidate just sets a start marker and waits for completion

class FitnessAccumulator:
    def __init__(self):
        self.force_errors = []
        self.contact_areas = []
        self.slip_events = 0
        ...

    def record_step(self, obs, ctrl_output):
        self.force_errors.append(abs(obs.force - obs.target))
        ...

    def compute_fitness(self) -> dict:
        return {
            "mean_force_error": np.mean(self.force_errors),
            "rms_force_error": np.sqrt(np.mean(np.square(self.force_errors))),
            ...
        }
```

Advantages:
- Every physics step contributes to fitness (no sampling gap).
- No cross-thread communication during evaluation.
- Fitness computation is deterministic (same steps → same fitness).

### Recommended: Hybrid (A + B)

Use Option B for metric accumulation (inline in PhysicsThread) and Option A for
completion signaling (Event). This gives both precise metrics and zero-overhead
waiting.

```python
def _evaluate_candidate(self, candidate, session):
    accumulator = FitnessAccumulator()
    eval_done = threading.Event()

    # Install accumulator and completion target
    session.state.start_eval(
        target_sim_time=session.state.sim_time + eval_duration,
        accumulator=accumulator,
        done_event=eval_done,
    )

    # Wait for physics thread to reach target
    timeout = eval_duration / speed_scale * 3  # generous safety margin
    if not eval_done.wait(timeout=timeout):
        log_event("eval_timeout", candidate_id=candidate.id)

    return accumulator.compute_fitness()
```

### Thread-safety for FitnessAccumulator

- Accumulator is written only by PhysicsThread, read only after `eval_done.set()`.
- This is a producer-consumer pattern with Event as synchronization barrier.
- No lock needed on the accumulator itself.

### Fallback for UI-mode evaluation

When running in UI mode (not headless optimization), the polling-based evaluation
must remain available because the UI thread and PhysicsThread already have an
established interaction pattern. Add a flag:

```python
if session.headless:
    return self._evaluate_candidate_event_driven(candidate, session)
else:
    return self._evaluate_candidate_polling(candidate, session)
```

## Implementation Checklist

1. [ ] Define `FitnessAccumulator` dataclass/class with `record_step()` and `compute_fitness()`.
2. [ ] Add `start_eval()` and `get_eval_metrics()` methods to SharedState.
3. [ ] Add `_eval_target`, `_eval_accumulator`, `_eval_event` fields to SharedState.
4. [ ] Modify PhysicsThread `run()` to check eval target and call `accumulator.record_step()`.
5. [ ] Set `_eval_event` when target sim_time reached.
6. [ ] Implement `_evaluate_candidate_event_driven()` using Event.wait().
7. [ ] Keep `_evaluate_candidate_polling()` as fallback for UI-mode.
8. [ ] Route to event-driven path when `session.headless == True`.
9. [ ] Map existing fitness fields to `FitnessAccumulator` outputs.
10. [ ] Handle timeout and error cases with structured logging.

## Validation Commands

```bash
# Optimization fitness components (exact metric values may shift — review)
python -m pytest src/tests/test_optimization_fitness_components.py -q

# Optimization evolution
python -m pytest src/tests/test_optimization_evolution_moving_average.py -q
python -m pytest src/tests/test_optimization_evolution_plot_data.py -q

# Parallel worker runtime
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py -q

# Runtime queue
python -m pytest src/tests/test_runtime_sample_queue.py -q
```

## Exit Criteria

1. Headless evaluation uses Event.wait() instead of time.sleep() polling.
2. FitnessAccumulator captures every physics step (no sampling gaps).
3. Fitness values are equivalent to polling-based baseline (±2% tolerance).
4. UI-mode evaluation unchanged (polling fallback preserved).
5. Timeout handling with structured logging for stalled evaluations.
6. All optimization and runtime tests pass.
7. Per-candidate evaluation wall-time reduced (measure with profiler).

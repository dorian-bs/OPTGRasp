---
type: prompt
status: active
updated: 2026-04-10
tags: [tech-debt, physics-thread, thread-safety, error-handling, dataclass]
depends-on: [prompt-1-shared-state-decomposition]
---

# Prompt 3 -- Physics Thread Mixin Hardening

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/runtime/physics/thread.py` (lines 875-1094, `run()` method),
> `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (lines 175-222, frame capture; lines 381-881, `_append_plot_and_debug`),
> `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (lines 628-746, `_compute_force_observation`),
> `src/robot_grasp/ui/runtime/physics/mixins/env.py` (lines 190-226, `_apply_sensor_state_buffers`).

## Objective

Fix critical thread-safety bugs, add a crash-safe exception handler to the
physics loop, introduce structured data types for force observations and
telemetry, decompose the 501-line `_append_plot_and_debug`, and remove dead code.

## Background

The physics thread has no top-level exception handler -- if any unhandled
exception escapes `run()`, the thread dies silently and the UI freezes without
feedback. There are lockless reads of `render_h/w` in the frame capture path
and lockless access to eval state. `_compute_force_observation` returns a
14-element positional tuple that makes call sites fragile. The 501-line
`_append_plot_and_debug` has two entirely separate code paths (headless vs full
telemetry) that share no logic. There are 5 bare `except Exception:` catches
and dead attributes.

## What to Implement

### 1. Add crash-safe exception handler to `run()`

Wrap the main `while not self._stop_event.is_set():` loop in a try/except that
catches `Exception` (this is the ONE legitimate place for a broad catch), logs
it via `log_event()`, signals SharedState, and re-raises:

```python
def run(self) -> None:
    try:
        self._wait_for_xml_selection()
        self.init_env()
        while not self._stop_event.is_set():
            # ... existing loop body
    except Exception:
        log_event("physics_thread_crash", level="CRITICAL",
                  error=traceback.format_exc())
        with self.state.lock:
            self.state.physics_thread_error = traceback.format_exc()
        raise
```

Add `physics_thread_error: str | None = None` to SharedState so the UI can
detect and display the crash.

### 2. Fix lockless read of `render_h/w` in frame capture

In `loop.py`, lines 210-212, move the render dimensions read inside the
existing lock block:

```python
with self.state.lock:
    # ... existing snapshot reads
    render_h = self.state.render_h
    render_w = self.state.render_w
# Use local render_h, render_w for allocation
rgba = np.ones((render_h, render_w, 4), dtype=np.float32)
```

### 3. Fix lockless eval state access (thread.py:1023-1034)

Wrap `check_eval_target()`, `_eval_sim_start`, and `_eval_done_event` reads in
`with self.state.lock:`. Alternatively, since prompt-1 fixes `check_eval_target`
to use the lock internally, just ensure the external accesses in `thread.py`
are also lock-protected.

### 4. Fix `_wait_for_xml_selection` to check `_stop_event`

```python
def _wait_for_xml_selection(self) -> None:
    while not self._stop_event.is_set():
        with self.state.lock:
            if self.state.xml_file:
                return
        time.sleep(0.1)
    raise RuntimeError("Physics thread stopped before XML was selected")
```

### 5. Introduce `ForceObservation` NamedTuple

Replace the 14-element tuple return from `_compute_force_observation`:

```python
class ForceObservation(NamedTuple):
    """Structured output from force observation computation."""
    adc_value: float
    force_value: float
    noise_free_force: float
    peak_force: float
    aggregate_force: float
    filtered_force: float
    # ... all 14 fields with names
```

Update all call sites (`_collect_force_observation_bundle` in sensor.py,
unpacking in thread.py `run()`) to use named access instead of positional
unpacking.

### 6. Decompose `_append_plot_and_debug` (501 lines → 2 focused methods)

The method has two entirely separate code paths:

```python
def _append_plot_and_debug(self, ...):
    if self._is_headless_fast_path():
        self._append_headless_telemetry(...)
    else:
        self._append_full_telemetry(...)
```

**`_append_headless_telemetry`** (~100 lines): Extract lines 416-517. This is
the fast path for optimization evaluation -- minimal telemetry, no plot data.

**`_append_full_telemetry`** (~350 lines): Extract lines 519-881. Further
decompose the debug payload construction (100-key dict literal) into:

```python
def _build_debug_payload(self, ...) -> dict:
    """Construct the debug info dictionary from current state."""
```

### 7. Replace bare `except Exception:` catches

Fix the 5 occurrences with specific exception types:

| Location | Current | Replace with |
|----------|---------|--------------|
| `sensor.py:322` | `except Exception:` | `except (AttributeError, IndexError, ValueError):` |
| `sensor.py:345` | `except Exception:` | `except (AttributeError, IndexError, ValueError):` |
| `control_lifecycle.py:290` | `except Exception:` | `except (RuntimeError, OSError):` |
| `loop.py:515` | `except Exception:` | `except (RuntimeError, AttributeError):` |
| `loop.py:880` | `except Exception:` | `except (RuntimeError, AttributeError):` |

### 8. Remove dead code

- Delete `self._sensor_noise_brown = {}` from `thread.py:170` (never read/written)
- Delete `adc_bounds = None` / `force_bounds = None` stubs and their dead
  conditional branches in `env.py:191-192, 222-225`
- Simplify redundant `_effective_fidelity_profile` branch in `thread.py:443-453`

### 9. Eliminate duplicated controller-lock read pattern

In `loop.py:417-544`, the `if ctrl_lock is not None:` / `else:` branches are
identical. Since `_controller_lock` is always initialized in `__init__`, remove
the `None` check and the `else` branch entirely:

```python
with self._controller_lock:
    ctrl_ref = self.ctrl
    ctrl_last_error = float(getattr(ctrl_ref, "last_error", 0.0)) if ctrl_ref else 0.0
    # ...
```

## Tests

No new test file needed. Existing tests cover the physics thread behavior.
The `ForceObservation` NamedTuple change is purely structural -- all call sites
are internal to the physics package.

Write one focused thread-safety test to `test_shared_state_sub_objects.py`
(created in prompt-1):

```python
def test_physics_thread_error_signaled_on_crash():
    """SharedState.physics_thread_error is set when physics thread crashes."""
```

## Verification

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_mixin_characterization.py -q
```

After completion, verify file sizes:
```bash
wc -l src/robot_grasp/ui/runtime/physics/thread.py
```
Must be under 1000 lines.

## Checkpoint Summary

- [ ] Top-level exception handler in `run()` with `physics_thread_error` signaling
- [ ] `render_h/w` read moved inside lock scope
- [ ] Eval state access lock-protected
- [ ] `_wait_for_xml_selection` checks `_stop_event`
- [ ] `ForceObservation` NamedTuple introduced; all call sites updated
- [ ] `_append_plot_and_debug` decomposed into headless + full telemetry paths
- [ ] 5 bare `except Exception:` catches replaced with specific types
- [ ] Dead code removed (`_sensor_noise_brown`, `adc_bounds`/`force_bounds` stubs)
- [ ] Duplicated controller-lock read pattern consolidated
- [ ] `thread.py` under 1000 lines
- [ ] All existing tests pass

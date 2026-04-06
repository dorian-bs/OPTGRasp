---
type: prompt
status: active
created: 2026-04-06
tags: [performance, telemetry, optimization-mode]
hotspot: H5
estimated-savings: "0.5s (50% of hotspot)"
risk: low
behavior-change: true
behavior-change-rationale: "Skips debug dict construction in headless optimization mode. Telemetry payload still published. Runtime health metrics still computed."
---

# Prompt 6 — Telemetry Thinning in Optimization Mode

## Context

Read [shared-context.md](shared-context.md) and `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` first.

## Problem

`_append_plot_and_debug()` in `loop.py` (line 369) is called **23,715 times**, costing
1.12s cumulative. Even when already stride-gated, each call:

1. Acquires `_controller_lock` to read 5 controller attributes (lines 412-427).
2. Acquires `self.state.lock` to read ~15 UI state attributes (lines 429-470).
3. Builds a full debug dict with **60+ keys** including sorted iterators, dict
   comprehensions, and string formatting (lines 607-704).
4. Acquires `self.state.lock` again to write queue + debug_info (lines 732-748).

From flamegraph stacks:
- 93,015 `getattr()` calls from this function alone
- 34,774 `dict.get()` calls
- 15,784 `sorted()` calls
- 22,780 `max()` calls
- 12,726 `dict.update()` calls

In headless optimization mode, the full debug dict is never displayed — no UI reads it.
The `build_debug` flag already exists (line 607) but it still builds a substantial
minimal dict and always runs the full MPC section and perf throughput section.

## Required Changes

### Step 1: Early-return guard for headless optimization

At the top of `_append_plot_and_debug`, before acquiring any locks, check if we can
skip entirely. This requires checking `optimization_running` and `headless_no_render`
which are on `self.state` behind a lock. To avoid the lock, cache these as local
flags set by the caller:

In `thread.py` where `_append_plot_and_debug` is called (~line 981), the caller
already has `optimization_running` and `headless_no_render` available. Add them as
parameters:

```python
def _append_plot_and_debug(
    self,
    obs,
    target,
    ...,
    # New parameters with backward-compatible defaults
    headless_optimization: bool = False,
):
```

### Step 2: Skip debug dict in headless optimization

When `headless_optimization=True`, skip the full debug dict construction entirely.
Still build the sample payload (needed for fitness evaluation) and the minimal
runtime health metrics:

```python
if headless_optimization:
    # Minimal path: queue sample + runtime health only, no debug dict
    ...construct sample_payload only...
    with self.state.lock:
        runtime_queue = getattr(self.state, "runtime_sample_queue", None)
        if sample_payload is not None and runtime_queue is not None:
            runtime_queue.append(sample_payload)
            self.state.runtime_sample_seq = int(getattr(self.state, "runtime_sample_seq", 0)) + 1
    return
```

### Step 3: Batch getattr under single lock

For the non-headless path, consolidate the two `self.state.lock` acquisitions into
one. Move the state reads (lines 429-470) and state writes (lines 732-748) into a
single `with self.state.lock:` block, storing the read values in locals first:

```python
with self.state.lock:
    # Read phase
    tactile_channels = list(getattr(self.state, "tactile_channels", []))
    # ... all other state reads ...
    # Write phase (at end of same block)
    if sample_payload is not None and runtime_queue is not None:
        runtime_queue.append(sample_payload)
    # ... all other state writes ...
```

This eliminates one lock acquire/release cycle per call.

### Behavior Change Documentation

- In headless optimization mode (`headless_no_render=True` and `optimization_running=True`),
  `debug_info` on SharedState will NOT be updated. This dict is only consumed by the
  Debug panel in the UI, which is not rendered in headless mode.
- The sample queue (used for fitness evaluation) continues to be populated.
- Runtime health metrics continue to be computed for the minimal debug payload.
- This is intentional: debug dict construction is pure overhead in headless mode.

## Files to Edit

- `src/robot_grasp/ui/runtime/physics/mixins/loop.py`
- `src/robot_grasp/ui/runtime/physics/thread.py` (caller site, ~line 981)

## Validation

```bash
python -m pytest src/tests/test_runtime_sample_queue.py \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py -q
```

Additionally, run a headless optimization for 2 generations and verify:
1. Fitness values are computed correctly (sample queue populated).
2. No crash from missing `debug_info` attributes.

## Done When

- [ ] `_append_plot_and_debug` has a `headless_optimization` parameter
- [ ] Headless path skips full debug dict but still populates sample queue
- [ ] Non-headless path consolidates state lock acquisitions
- [ ] Caller in thread.py passes correct headless flag
- [ ] All runtime and dashboard tests pass
- [ ] Behavior change is explicit: debug_info not updated in headless mode

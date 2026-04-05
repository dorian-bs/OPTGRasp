---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, lock, shared-state, thread-safety]
decision: 2A
---

# Prompt 2A — Lock Consolidation and State Snapshot

## Prompt Text

You are executing OPT optimization throughput overhaul batch 2A.

Objective:
- Replace 13+ scattered SharedState lock acquisitions per physics loop iteration
  with a single bulk snapshot read at the top of each loop cycle.
- Provide a headless worker path that minimizes or bypasses locking entirely.
- Estimated impact: eliminate ~6,500+ lock operations/second at 500 Hz loop rate.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.

Primary scope:
- `src/robot_grasp/ui/runtime/physics/thread.py` (main loop lock reads)
- `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py` (controller param sync)
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (timing/scaling reads)
- `src/robot_grasp/ui/runtime/shared/state.py` (snapshot API)

## Problem Analysis

### Current lock usage pattern

In `PhysicsThread.run()`, every physics loop iteration accesses SharedState through
`self.state.<property>` calls, each of which acquires and releases `self._lock` (RLock).

Identified lock-acquiring reads per iteration:
1. `optimization_running` — loop.py timing
2. `speed_scale` — loop.py timing
3. `controller_type` — control_lifecycle.py
4. `mpc_horizon` — control_lifecycle.py
5. `mpc_q_weight` — control_lifecycle.py
6. `mpc_r_weight` — control_lifecycle.py
7. `target_force_n` — control_lifecycle.py
8. `kp`, `ki`, `kd` — control_lifecycle.py (3 reads)
9. `sensor_model_name` — sensor mixin
10. `active_sensor_channels` — sensor mixin
11. `fidelity_profile` — loop.py
12. `sim_paused` — thread.py run loop
13. `scenario_reset_requested` — thread.py run loop
Plus additional reads for telemetry and dashboard sync.

Total: 13-20 lock acquire/release cycles per iteration.

### Why this matters

- RLock acquire/release: ~200-500ns per operation on macOS (Python GIL contention).
- At 500 Hz loop rate: 13 × 500 = 6,500 lock ops/second minimum.
- In parallel optimization with 4-8 workers: shared GIL contention multiplied.
- Lock contention is disproportionate to data freshness needs — most parameters
  change at <1 Hz (UI slider events), reading them at 500 Hz is pure waste.

### Headless worker opportunity

During optimization, workers run headless (no UI). They create their own SharedState
instance that is accessed only from the worker's own thread. There is zero
contention. Yet the same locking code runs because the PhysicsThread code path
is shared.

## Implementation Plan

### Step 1: SharedState snapshot API

Add a `snapshot()` method to SharedState that reads all physics-relevant fields
under a single lock acquisition and returns a frozen dataclass or NamedTuple:

```python
@dataclass(frozen=True)
class PhysicsStateSnapshot:
    speed_scale: float
    optimization_running: bool
    controller_type: str
    mpc_horizon: int
    mpc_q_weight: float
    mpc_r_weight: float
    target_force_n: float
    kp: float
    ki: float
    kd: float
    sensor_model_name: str
    active_sensor_channels: list
    fidelity_profile: str
    sim_paused: bool
    scenario_reset_requested: bool
    # ... other physics-relevant fields

def snapshot(self) -> PhysicsStateSnapshot:
    with self._lock:
        return PhysicsStateSnapshot(
            speed_scale=self._speed_scale,
            optimization_running=self._optimization_running,
            # ... direct attribute access, no property overhead
        )
```

### Step 2: Physics loop snapshot consumption

Modify `PhysicsThread.run()` to take one snapshot at the top of each iteration:

```python
while self._running:
    snap = self.state.snapshot()
    # All downstream methods receive snap instead of self.state
    self._advance_controller_with_sim_time(snap)
    self._collect_force_observation_bundle(snap)
    ...
```

Update all mixin methods to accept and use snapshot fields instead of calling
`self.state.<property>`.

### Step 3: Headless worker lock bypass

For headless optimization workers, provide a `LockFreeState` wrapper:

```python
class LockFreeState:
    """SharedState-compatible interface without locking for single-threaded workers."""

    def snapshot(self) -> PhysicsStateSnapshot:
        # Direct read without lock — safe when single-threaded
        return PhysicsStateSnapshot(...)
```

Or simpler: Add a `headless` flag to SharedState that makes `_lock` a no-op:

```python
class SharedState:
    def __init__(self, *, headless: bool = False):
        self._lock = threading.RLock() if not headless else _NoOpLock()
```

Where `_NoOpLock` is a context manager that does nothing.

### Step 4: Change-detection for controller params

Controller parameters (kp, ki, kd, horizon, weights) change only via UI.
Add a `_params_version` counter that increments on any setter call.
Skip `sync_controller_params()` entirely when version hasn't changed:

```python
def sync_controller_params(self, snap):
    if snap.params_version == self._last_params_version:
        return
    self._last_params_version = snap.params_version
    # ... actual sync logic
```

## Thread-Safety Constraints

- **Snapshot consistency**: All fields in a snapshot must be read under a single lock.
  This prevents torn reads (e.g., horizons from old config + weights from new config).
- **Write path unchanged**: UI thread writes to SharedState properties as before.
  Only the read path changes.
- **Headless flag**: Must be set at construction time only. No runtime switching.
- **PhysicsStateSnapshot must be immutable**: Use `frozen=True` dataclass.

## Implementation Checklist

1. [ ] Define `PhysicsStateSnapshot` frozen dataclass with all physics-relevant fields.
2. [ ] Add `snapshot()` method to SharedState under single lock acquisition.
3. [ ] Add `_params_version` counter, increment on controller parameter setters.
4. [ ] Modify `PhysicsThread.run()` to call `snapshot()` once per iteration.
5. [ ] Update `sync_controller_params()` to accept snapshot and check version.
6. [ ] Update `_optimization_speed_scale()`, `_optimization_sim_batches()`, etc. to use snapshot.
7. [ ] Update sensor mixin to use snapshot for model_name and channel selection.
8. [ ] Add `headless` flag to SharedState with `_NoOpLock` for optimization workers.
9. [ ] Set `headless=True` in `_parallel_batch_worker_init()`.
10. [ ] Preserve all existing SharedState property interfaces for UI thread.

## Validation Commands

```bash
# SharedState / UI thread safety
python -m pytest src/tests/test_shared_state_controller_io.py -q

# Dashboard helpers
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

# Controller lifecycle
python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Full runtime loop
python -m pytest src/tests/test_runtime_sample_queue.py -q
```

## Exit Criteria

1. Physics loop uses `snapshot()` — at most 1 lock acquisition per iteration.
2. `PhysicsStateSnapshot` is a frozen dataclass with all needed fields.
3. Headless workers use `_NoOpLock` via `headless=True` flag.
4. Controller param sync skips when `params_version` unchanged.
5. All SharedState and controller lifecycle tests pass.
6. No functional behavior change — same simulation results with snapshot vs per-field reads.
7. Thread-safety of write path preserved (UI still writes through properties).

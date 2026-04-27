---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, latency, observation-delay, sensing]
depends-on: []
---

# Prompt 2 — Observation Latency Modeling

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (sensor pipeline),
> `src/robot_grasp/simulator/pinch_task.py` (observation assembly, lines 631-950),
> `src/robot_grasp/ui/runtime/shared/state.py` (SharedState fields).

## Objective

Create a configurable observation delay system that models real-world
sensor communication latency. Real tactile sensors have 0.5–10 ms delays
from measurement to controller availability. The current pipeline applies
sensor readings instantaneously within the same timestep.

## Background

Real sensor communication delays arise from:
- **ADC conversion time**: 0.1-1 ms for typical force sensors
- **Bus latency**: SPI/I2C/USB at 0.5-5 ms depending on bus speed
- **Processing pipeline**: filtering and calibration add 0.1-2 ms
- **Aggregation**: multi-channel sensors may batch readings

These delays mean the controller acts on slightly stale information —
a critical sim-to-real gap for high-bandwidth force control.

## What to Implement

### 1. Observation Delay Buffer

Create `src/robot_grasp/simulator/observation_delay.py` (~100 lines):

```python
class ObservationDelayBuffer:
    """Ring buffer that delays sensor observations by a configurable latency.

    Stores timestamped observation snapshots and returns the most recent
    observation whose timestamp is at least `delay_s` seconds old.
    When delay is 0.0, passes through with no buffering overhead.
    """

    def __init__(self, delay_s: float = 0.0, max_buffer_size: int = 64):
        self._delay_s = max(0.0, float(delay_s))
        self._buffer: collections.deque[tuple[float, dict]] = collections.deque(
            maxlen=max_buffer_size
        )
        self._last_output: dict | None = None

    def push(self, sim_time: float, observation: dict) -> None:
        """Record a new observation at the given simulation time."""

    def read(self, current_time: float) -> dict | None:
        """Return the most recent observation that is at least delay_s old.

        Returns None only if the buffer is empty (e.g., first step).
        """

    def reset(self) -> None:
        """Clear the buffer (called on scenario reset)."""

    @property
    def delay_s(self) -> float:
        """Current delay in seconds."""

    @delay_s.setter
    def delay_s(self, value: float) -> None:
        """Update delay. Clears buffer if delay changes significantly."""
```

### 2. Per-Channel Delay Support

Different sensor types may have different latencies. Support per-channel
delay overrides:

```python
class MultiChannelDelayBuffer:
    """Manages per-channel observation delay buffers."""

    def __init__(self, default_delay_s: float = 0.0):
        self._default_delay_s = default_delay_s
        self._channel_buffers: dict[str, ObservationDelayBuffer] = {}
        self._channel_delays: dict[str, float] = {}

    def set_channel_delay(self, channel: str, delay_s: float) -> None:
        """Set latency for a specific sensor channel."""

    def push(self, sim_time: float, channel: str, value: float) -> None:
        """Record a channel reading at the given simulation time."""

    def read_all(self, current_time: float) -> dict[str, float | None]:
        """Return delayed readings for all channels."""

    def reset(self) -> None:
        """Clear all channel buffers."""
```

### 3. SharedState Fields

Add to `state.py`:
```python
# Observation latency
observation_delay_enabled: bool = False
observation_delay_global_ms: float = 0.0   # global delay in milliseconds
observation_delay_per_channel: bool = False  # enable per-channel overrides
```

Add to `constants.py`:
```python
OBSERVATION_DELAY_MS_MIN = 0.0
OBSERVATION_DELAY_MS_MAX = 20.0
OBSERVATION_DELAY_MS_DEFAULT = 0.0
```

### 4. Sensor Mixin Integration

In `PhysicsThreadSensorMixin._compute_force_observation()` (sensor.py),
insert the delay buffer between noise application and controller-facing
output:

```python
# After noise application, before force filtering:
if self._observation_delay_enabled:
    self._obs_delay_buffer.push(sim_time, channel, noisy_reading)
    delayed_reading = self._obs_delay_buffer.read(sim_time, channel)
    if delayed_reading is not None:
        noisy_reading = delayed_reading
    # else: use current reading (first step, buffer not yet filled)
```

### 5. Zero-Delay Fast Path

When `observation_delay_global_ms == 0.0`, the delay buffer must be
completely bypassed — no allocation, no ring buffer operations. This
preserves existing performance for the common case.

## Fidelity Profile Behavior

| Profile | Behavior |
|---------|----------|
| faithful | Full delay if enabled and > 0 ms |
| balanced | Full delay if enabled |
| throughput | Capped at 2 ms max |
| optimization | Disabled (zero-delay fast path) |

## Physical Constraints

- Delay must be non-negative and ≤ 20 ms (above this, force control
  becomes unstable and the sim is unrealistic for a different reason)
- Buffer size = max(1, ceil(delay_s / mujoco_dt)) + safety margin of 4
- On delay change: flush buffer to prevent stale-data artifacts
- On scenario reset: clear all buffers

## Tests

Create `src/tests/test_observation_delay.py` (~100 lines):

1. **Zero delay passthrough**: delay=0 → output == input, no buffer allocated
2. **Constant delay**: push readings at 1kHz, read at delay=5ms → output
   is 5 steps behind
3. **Buffer ordering**: readings returned in FIFO order
4. **Reset clears state**: after reset, buffer is empty, first read returns None
5. **Delay change flushes buffer**: changing delay_s clears stale entries
6. **Per-channel independence**: channel A at 2ms, channel B at 5ms,
   readings delayed independently
7. **Edge: delay > buffer time**: gracefully returns oldest available reading
8. **Determinism**: identical push sequences → identical read sequences

## Verification

```bash
python -m pytest src/tests/test_observation_delay.py -q
python -m pytest src/tests/test_physics_sensor_mixin.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `ObservationDelayBuffer` with ring buffer and zero-delay fast path
- [ ] `MultiChannelDelayBuffer` for per-channel delays
- [ ] SharedState fields (enabled, global_ms, per_channel)
- [ ] Sensor mixin integration point in `_compute_force_observation()`
- [ ] Fidelity profile gating (disabled in optimization mode)
- [ ] All tests green, total test count

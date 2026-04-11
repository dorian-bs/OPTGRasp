---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, actuator-noise, control, motor]
depends-on: []
---

# Prompt 3 — Actuator Noise Pipeline

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (sensor noise at
> lines 29-153 — this is the template), `src/robot_grasp/ui/runtime/shared/state.py`,
> `src/robot_grasp/ui/runtime/shared/constants.py`,
> `src/robot_grasp/ui/runtime/physics/thread.py` (stepping loop).

## Objective

Create an actuator noise pipeline that mirrors the existing sensor noise
architecture. Real actuators exhibit position noise, velocity noise,
backlash/deadband, and occasional stick-slip events. The current simulation
treats actuator outputs as ideal — the control command maps perfectly to
MuJoCo `ctrl` values with no perturbation.

## Background

Real robotic actuators introduce noise through:
- **Position servo error**: ±0.1-2% of range, Gaussian
- **Velocity noise**: proportional to speed, brownian drift
- **Backlash/deadband**: discrete reversal hysteresis (0.5-5% of range)
- **Stick-slip**: occasional large corrections when static friction breaks

These effects mean the actual finger position/force differs from the
commanded value, which is critical for force-controlled grasping.

## What to Implement

### 1. Actuator Noise Module

Create `src/robot_grasp/robotics/control/actuator_noise.py` (~180 lines):

```python
class ActuatorNoiseModel:
    """Four-component actuator noise model mirroring the sensor noise architecture.

    Components:
    - white: Gaussian servo positioning jitter
    - drift: Low-frequency brown noise (motor heating, encoder drift)
    - backlash: Reversal-dependent hysteresis deadband
    - stiction: Occasional stick-slip impulse when direction reverses
    """

    def __init__(self, seed: int | None = None):
        self._rng = np.random.default_rng(seed)
        self._drift_states: dict[str, float] = {}
        self._last_commands: dict[str, float] = {}
        self._last_directions: dict[str, int] = {}  # -1, 0, +1

    def apply(
        self,
        actuator_id: str,
        command: float,
        components: dict[str, dict],
        timing: dict,
    ) -> float:
        """Apply actuator noise to a single control command.

        Args:
            actuator_id: Unique actuator identifier for stateful noise.
            command: Clean control command from controller output.
            components: Per-component {enabled, scale} dicts.
            timing: Timing dict from _actuator_noise_timing().

        Returns:
            Noisy command value.
        """

    def reset(self) -> None:
        """Clear all stateful noise (drift states, last commands, directions)."""
```

### 2. Component Details

#### White (Position Jitter)
```python
# Gaussian servo noise, amplitude proportional to command magnitude
sigma = scale * 0.02 * max(0.1, abs(command)) * sqrt_dt_ratio
noisy = command + rng.normal(0.0, sigma)
```

Key difference from sensor white noise: actuator noise sigma is 0.02
(vs sensor's 0.03) because actuator servos are typically more precise
than sensor ADCs at the same scale.

#### Drift (Motor Heating / Encoder Drift)
```python
# AR(1) drift with slower decay than sensor pink noise
nominal_decay = 0.995  # (vs sensor's 0.98 — actuators drift more slowly)
sigma = scale * 0.02 * max(0.1, abs(command))
decay = max(0.0, min(0.9999, nominal_decay ** dt_ratio))
# innovation uses same time-scaling as sensor pink
prev = self._drift_states.get(actuator_id, 0.0)
drift = decay * prev + rng.normal(0.0, sigma * 0.15 * innovation_scale)
self._drift_states[actuator_id] = drift
noisy += drift
```

#### Backlash (Reversal Deadband)
```python
# When command reverses direction, apply a deadband
last_cmd = self._last_commands.get(actuator_id, command)
direction = np.sign(command - last_cmd)
last_direction = self._last_directions.get(actuator_id, 0)

if direction != 0 and last_direction != 0 and direction != last_direction:
    # Direction reversed — apply backlash deadband
    deadband = scale * 0.01 * max(0.1, abs(command))
    noisy = noisy + direction * deadband * 0.5  # half the deadband on each side

self._last_commands[actuator_id] = command
if direction != 0:
    self._last_directions[actuator_id] = int(direction)
```

#### Stiction (Stick-Slip Impulse)
```python
# Occasional impulse when static friction breaks during direction change
p_nominal = min(0.02, 0.001 + 0.015 * scale)
p_stiction = max(0.0, min(1.0, 1.0 - (1.0 - p_nominal) ** dt_ratio))

if direction != 0 and last_direction != 0 and direction != last_direction:
    if rng.uniform(0.0, 1.0) < p_stiction:
        impulse = direction * scale * 0.05 * max(0.1, abs(command))
        noisy += impulse
```

### 3. Timing Function

```python
def _actuator_noise_timing(self) -> dict:
    """Return timing factors for actuator noise, mirroring sensor pattern."""
    # Same structure as _sensor_noise_timing() but keyed to control rate
    nominal_dt = 1.0 / max(1e-3, self.control_rate)
    ...
```

### 4. SharedState Fields

Add to `state.py`:
```python
# Actuator noise
actuator_noise_master_enabled: bool = False
actuator_noise_white_enabled: bool = False
actuator_noise_drift_enabled: bool = False
actuator_noise_backlash_enabled: bool = False
actuator_noise_stiction_enabled: bool = False
actuator_noise_white_scale: float = 0.0
actuator_noise_drift_scale: float = 0.0
actuator_noise_backlash_scale: float = 0.0
actuator_noise_stiction_scale: float = 0.0
```

Add to `constants.py`:
```python
ACTUATOR_NOISE_COMPONENT_KEYS = ("white", "drift", "backlash", "stiction")
ACTUATOR_NOISE_SCALE_MIN = 0.0
ACTUATOR_NOISE_SCALE_MAX = 3.0
ACTUATOR_NOISE_DESCRIPTIONS = {
    "white": "Gaussian servo positioning jitter from motor encoder noise",
    "drift": "Low-frequency brownian drift from motor heating or encoder wear",
    "backlash": "Reversal-dependent hysteresis deadband in gear train",
    "stiction": "Occasional stick-slip impulse when static friction breaks",
}
```

### 5. Physics Thread Integration

In `physics/thread.py`, in the control output application path (after
controller produces `ctrl_output` and before writing to `data.ctrl`):

```python
if self._actuator_noise_enabled:
    for i, actuator_id in enumerate(self._actuator_ids):
        ctrl_output[i] = self._actuator_noise_model.apply(
            actuator_id, ctrl_output[i], components, timing
        )
```

### 6. Lite Mode for Optimization

Mirror sensor noise: optimization fidelity → white noise only.

```python
def apply_lite(self, actuator_id: str, command: float, components: dict, timing: dict) -> float:
    """White-noise-only actuator noise for optimization mode."""
```

## Fidelity Profile Behavior

| Profile | Behavior |
|---------|----------|
| faithful | Full noise (4 components) |
| balanced | Full noise |
| throughput | White + drift only (skip backlash/stiction) |
| optimization | White only (lite mode) |

## Physical Constraints

- Noisy command must remain within MuJoCo actuator limits (`model.actuator_ctrlrange`)
- Backlash deadband must not exceed 10% of actuator range (hard clamp)
- Drift state must be reset on scenario change
- All noise RNG must be seed-controlled for determinism

## Tests

Create `src/tests/test_actuator_noise.py` (~120 lines):

1. **All disabled**: output == input when master disabled
2. **White noise**: Gaussian distribution, zero mean, sigma proportional to command
3. **Drift**: AR(1) autocorrelation, slow decay (>0.99 per step)
4. **Backlash**: deadband only on direction reversal, not on same-direction updates
5. **Stiction**: impulse probability bounded, direction-signed
6. **Reset**: all stateful components cleared
7. **Determinism**: same seed + same command sequence → identical output
8. **Ctrl range clamping**: noisy output stays within actuator limits
9. **Lite mode**: only white noise in optimization profile

## Verification

```bash
python -m pytest src/tests/test_actuator_noise.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `ActuatorNoiseModel` with 4 components mirroring sensor architecture
- [ ] SharedState fields (master + 4 component enables/scales)
- [ ] Constants matching sensor noise pattern
- [ ] Physics thread integration in ctrl output path
- [ ] Lite mode for optimization fidelity
- [ ] Ctrl range clamping safety
- [ ] All tests green, total test count

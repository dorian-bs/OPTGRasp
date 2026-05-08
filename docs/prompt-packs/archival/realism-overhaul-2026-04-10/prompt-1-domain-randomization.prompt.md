---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, domain-randomization, physics, sim2real]
depends-on: []
---

# Prompt 1 — Domain Randomization Engine

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/robotics/sensing/constants.py` (material profiles),
> `src/robot_grasp/robotics/sensing/calibration.py` (material → MuJoCo),
> `src/robot_grasp/ui/runtime/shared/state.py` (SharedState fields),
> `src/robot_grasp/ui/runtime/physics/thread.py` (reset lifecycle).

## Objective

Create a composable domain randomization module that applies per-episode
randomization of physics, sensor, and material parameters at scenario
reset time. The module must be consumable by both the interactive physics
thread and headless optimization workers.

## What to Implement

### 1. Randomization Config Schema

Create `src/robot_grasp/config/domain_randomization.py` (~200 lines):

```python
@dataclass
class DomainRandomizationConfig:
    """Per-episode physics and sensor parameter randomization."""

    enabled: bool = False
    seed: int | None = None  # None = non-deterministic; int = reproducible

    # --- Physics parameters ---
    gravity_noise_std: float = 0.0       # std dev of gravity perturbation (m/s^2)
    timestep_jitter_pct: float = 0.0     # max % jitter on mujoco timestep

    # --- Object parameters ---
    object_mass_range: tuple[float, float] = (1.0, 1.0)     # (min, max) multiplier
    object_friction_range: tuple[float, float] = (1.0, 1.0)  # multiplier
    object_size_range: tuple[float, float] = (1.0, 1.0)      # uniform scale multiplier

    # --- Tip material parameters ---
    young_modulus_range: tuple[float, float] = (1.0, 1.0)     # multiplier on profile value
    damping_range: tuple[float, float] = (1.0, 1.0)           # multiplier
    poisson_range: tuple[float, float] = (1.0, 1.0)           # multiplier
    friction_range: tuple[float, float] = (1.0, 1.0)          # multiplier

    # --- Sensor parameters ---
    sensor_stiffness_range: tuple[float, float] = (1.0, 1.0)  # N1 stiffness multiplier
    sensor_deadzone_range: tuple[float, float] = (1.0, 1.0)   # N1 deadzone multiplier
    sensor_noise_scale_range: tuple[float, float] = (1.0, 1.0) # noise level multiplier

    # --- Control parameters ---
    actuator_delay_range: tuple[float, float] = (0.0, 0.0)    # seconds
    control_latency_range: tuple[float, float] = (0.0, 0.0)   # additional ms

    # --- Environment ---
    temperature_range: tuple[float, float] = (22.0, 22.0)     # Celsius
```

### 2. Randomization Sampler

```python
class DomainRandomizer:
    """Sample per-episode parameter perturbations from configured ranges."""

    def __init__(self, config: DomainRandomizationConfig):
        self._config = config
        self._rng = np.random.default_rng(config.seed)

    def sample_episode(self) -> DomainRandomizationSample:
        """Draw a complete set of randomized parameters for one episode.

        Returns a frozen dataclass with all randomized values.
        """

    def reset_seed(self, seed: int | None = None) -> None:
        """Reset RNG for reproducible episode sequences."""
```

### 3. Randomization Sample (Frozen Snapshot)

```python
@dataclass(frozen=True)
class DomainRandomizationSample:
    """Immutable snapshot of randomized parameters for one episode."""

    gravity_offset: float            # added to nominal gravity Z
    timestep_multiplier: float       # multiplied into mujoco dt
    object_mass_multiplier: float
    object_friction_multiplier: float
    object_size_multiplier: float
    young_modulus_multiplier: float
    damping_multiplier: float
    poisson_multiplier: float
    friction_multiplier: float
    sensor_stiffness_multiplier: float
    sensor_deadzone_multiplier: float
    sensor_noise_scale_multiplier: float
    actuator_delay_s: float
    control_latency_ms: float
    temperature_c: float

    def as_dict(self) -> dict[str, float]:
        """Flat dict for logging and telemetry."""
```

### 4. Application Functions

```python
def apply_to_mujoco_model(
    sample: DomainRandomizationSample,
    model: mujoco.MjModel,
    object_body_id: int,
    tip_geom_ids: list[int],
) -> None:
    """Apply randomized physics parameters to a MuJoCo model in-place.

    Must be called AFTER mj_resetData and BEFORE the first mj_step.
    Modifies: model.body_mass, model.geom_friction, model.opt.gravity,
    model.geom_size (for object), model.geom_solref/solimp (for tips).
    """

def apply_to_sensor_context(
    sample: DomainRandomizationSample,
    sensor_context: dict,
) -> dict:
    """Return a new sensor context dict with randomized parameters.

    Modifies: stiffness, deadzone, noise scale. Does not mutate input.
    """

def apply_to_controller_config(
    sample: DomainRandomizationSample,
    controller_config: dict,
) -> dict:
    """Return controller config with randomized latency/delay."""
```

### 5. SharedState Integration

Add to `state.py`:
```python
# Domain randomization
domain_randomization_enabled: bool = False
domain_randomization_seed: int | None = None
domain_randomization_intensity: float = 0.0  # 0.0 = none, 1.0 = full range
```

The intensity parameter scales all range widths linearly — at 0.5, ranges
are halved around their midpoints. This gives the UI a single slider for
"how much randomization" while individual ranges remain tunable in config.

### 6. Physics Thread Integration

In `physics/thread.py`, at the reset point (after `_reset_scenario()`):

```python
if self._domain_randomization_enabled:
    sample = self._domain_randomizer.sample_episode()
    apply_to_mujoco_model(sample, self.model, ...)
    self._current_dr_sample = sample
    log_event("domain_randomization_applied", sample.as_dict())
```

### 7. Headless/Optimization Integration

The `DomainRandomizer` must be instantiable by optimization workers without
any UI dependency. Workers pass `DomainRandomizationConfig` from the
optimization config JSON and call `sample_episode()` per candidate
evaluation.

## Fidelity Profile Behavior

| Profile | Behavior |
|---------|----------|
| faithful | Full randomization if enabled |
| balanced | Full randomization if enabled |
| throughput | Reduced ranges (50% intensity cap) |
| optimization | Disabled (deterministic evaluation for CMA-ES) |

**Important**: CMA-ES requires deterministic fitness evaluation. Domain
randomization in optimization mode must either be disabled or use
seed-locked sequences that produce identical samples for the same
candidate index across generations.

## Tests

Create `src/tests/test_domain_randomization.py` (~150 lines):

1. **Config defaults**: All ranges are identity (1.0, 1.0), enabled=False
2. **Sample determinism**: Same seed → identical sample sequences
3. **Intensity scaling**: intensity=0.0 → all multipliers 1.0;
   intensity=1.0 → full range; intensity=0.5 → half range
4. **MuJoCo application**: Verify model.body_mass changes after apply
5. **Sensor context**: Verify stiffness/deadzone modifications
6. **Reset**: Verify seed reset produces reproducible sequences
7. **Fidelity gate**: optimization profile → DR disabled

## Verification

```bash
python -m pytest src/tests/test_domain_randomization.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `DomainRandomizationConfig` dataclass with all fields
- [ ] `DomainRandomizer` with seed-locked sampling
- [ ] `DomainRandomizationSample` frozen snapshot
- [ ] `apply_to_mujoco_model()` modifies model params
- [ ] `apply_to_sensor_context()` returns modified context
- [ ] SharedState fields for UI integration
- [ ] Physics thread reset integration point
- [ ] All tests green, total test count

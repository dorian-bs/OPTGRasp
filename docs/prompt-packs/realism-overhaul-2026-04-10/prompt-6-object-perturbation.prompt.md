---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, object-perturbation, pose-noise, domain-randomization]
depends-on: [prompt-1-domain-randomization]
---

# Prompt 6 — Structured Object Perturbation System

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/runtime/physics/mixins/env.py` (object noise stub at
> line 80), `src/robot_grasp/ui/runtime/shared/state.py` (`object_noise_scale`
> field at 197), `src/robot_grasp/simulator/pinch_task.py` (object body setup),
> `src/robot_grasp/config/domain_randomization.py` (from Prompt 1).

## Objective

Replace the scalar `object_noise_scale` stub with a structured SE(3) pose
perturbation and geometry variation system. Real-world object grasping
faces variation in object position, orientation, size, mass, and surface
properties. The current system applies a single scalar multiplier that
does not capture the structured nature of these perturbations.

## Background

The sim-to-real gap in object handling comes from:
- **Pose uncertainty**: ±1-5 mm position, ±2-10° orientation from
  perception/placement errors
- **Mass variation**: ±5-20% from manufacturing tolerances or contents
- **Size variation**: ±1-5% from tolerance or perception error
- **Surface variation**: friction coefficient varies ±10-30% across
  object surface (heterogeneous surface)
- **Center of mass offset**: real objects rarely have CoM at geometric center

## What to Implement

### 1. Object Perturbation Module

Create `src/robot_grasp/simulator/object_perturbation.py` (~130 lines):

```python
@dataclass
class ObjectPerturbationConfig:
    """Configuration for structured object perturbation.

    All ranges define the maximum perturbation at intensity=1.0.
    Actual perturbation is scaled by the global intensity parameter.
    """

    enabled: bool = False

    # Pose perturbation
    position_noise_mm: float = 0.0       # max displacement per axis (mm)
    orientation_noise_deg: float = 0.0   # max rotation per axis (degrees)

    # Geometry perturbation
    mass_noise_pct: float = 0.0          # max mass variation (%)
    size_noise_pct: float = 0.0          # max uniform scale variation (%)
    com_offset_mm: float = 0.0           # max center-of-mass offset per axis (mm)

    # Surface perturbation
    friction_noise_pct: float = 0.0      # max friction coefficient variation (%)
    friction_anisotropy: float = 0.0     # ratio of tangent/torsional friction noise


@dataclass(frozen=True)
class ObjectPerturbationSample:
    """Immutable snapshot of an object perturbation for one episode."""

    position_offset_m: tuple[float, float, float]      # (dx, dy, dz) in meters
    orientation_offset_rad: tuple[float, float, float]  # (rx, ry, rz) Euler angles
    mass_multiplier: float
    size_multiplier: float
    com_offset_m: tuple[float, float, float]
    friction_multiplier: float
    friction_anisotropy_ratio: float

    def as_dict(self) -> dict[str, float]:
        """Flat dict for logging."""
```

### 2. SE(3) Perturbation Sampler

```python
class ObjectPerturbationSampler:
    """Sample structured object perturbations from configured ranges."""

    def __init__(self, config: ObjectPerturbationConfig, seed: int | None = None):
        self._config = config
        self._rng = np.random.default_rng(seed)

    def sample(self, intensity: float = 1.0) -> ObjectPerturbationSample:
        """Draw a perturbation sample scaled by intensity ∈ [0, 1].

        Position: uniform in [-max, +max] per axis
        Orientation: uniform in [-max, +max] per axis (small angle approx OK for <15°)
        Mass/size/friction: log-normal to ensure positivity
        CoM offset: uniform per axis
        """

    def reset_seed(self, seed: int | None = None) -> None:
        """Reset RNG for reproducibility."""
```

**Sampling details:**
```python
def sample(self, intensity: float = 1.0) -> ObjectPerturbationSample:
    intensity = max(0.0, min(1.0, float(intensity)))
    cfg = self._config

    # Position: uniform per axis in meters
    pos_max = cfg.position_noise_mm * 1e-3 * intensity
    dx, dy, dz = self._rng.uniform(-pos_max, pos_max, size=3)

    # Orientation: uniform per axis in radians
    rot_max = math.radians(cfg.orientation_noise_deg * intensity)
    rx, ry, rz = self._rng.uniform(-rot_max, rot_max, size=3)

    # Mass: log-normal to ensure positivity
    mass_sigma = (cfg.mass_noise_pct / 100.0) * intensity
    mass_mult = float(np.exp(self._rng.normal(0.0, mass_sigma))) if mass_sigma > 0 else 1.0

    # Size: same approach
    size_sigma = (cfg.size_noise_pct / 100.0) * intensity
    size_mult = float(np.exp(self._rng.normal(0.0, size_sigma))) if size_sigma > 0 else 1.0

    # CoM offset: uniform per axis in meters
    com_max = cfg.com_offset_mm * 1e-3 * intensity
    cx, cy, cz = self._rng.uniform(-com_max, com_max, size=3) if com_max > 0 else (0, 0, 0)

    # Friction: log-normal
    fric_sigma = (cfg.friction_noise_pct / 100.0) * intensity
    fric_mult = float(np.exp(self._rng.normal(0.0, fric_sigma))) if fric_sigma > 0 else 1.0

    return ObjectPerturbationSample(
        position_offset_m=(float(dx), float(dy), float(dz)),
        orientation_offset_rad=(float(rx), float(ry), float(rz)),
        mass_multiplier=mass_mult,
        size_multiplier=size_mult,
        com_offset_m=(float(cx), float(cy), float(cz)),
        friction_multiplier=fric_mult,
        friction_anisotropy_ratio=cfg.friction_anisotropy * intensity,
    )
```

### 3. MuJoCo Application

```python
def apply_object_perturbation(
    sample: ObjectPerturbationSample,
    model: mujoco.MjModel,
    data: mujoco.MjData,
    object_body_id: int,
) -> None:
    """Apply structured perturbation to the grasped object in MuJoCo.

    Must be called AFTER mj_resetData and BEFORE the first mj_step.

    Modifies:
    - data.qpos (object free joint): position and quaternion offset
    - model.body_mass[object_body_id]: mass multiplier
    - model.body_ipos[object_body_id]: CoM offset
    - model.geom_size (object geoms): size multiplier
    - model.geom_friction (object geoms): friction multiplier
    """
```

### 4. SharedState Fields

Replace the scalar stub with structured fields:

```python
# Object perturbation (replaces object_noise_scale)
object_perturbation_enabled: bool = False
object_perturbation_intensity: float = 0.0  # [0, 1] global intensity

# Per-dimension max perturbation (at intensity=1.0)
object_position_noise_mm: float = 2.0
object_orientation_noise_deg: float = 5.0
object_mass_noise_pct: float = 10.0
object_size_noise_pct: float = 3.0
object_com_offset_mm: float = 1.0
object_friction_noise_pct: float = 15.0
```

**Backward compatibility**: Keep `object_noise_scale` as a deprecated alias
that maps to `object_perturbation_intensity`. When `object_noise_scale`
is set and `object_perturbation_enabled` is False, use the old scalar
behavior. Log a deprecation warning via `log_event()`.

### 5. Integration with Domain Randomization

When domain randomization (Prompt 1) is active, the `object_mass_range`,
`object_friction_range`, and `object_size_range` from DR config should
compose with object perturbation:

```python
# Total perturbation = DR multiplier * object perturbation multiplier
effective_mass = nominal_mass * dr_sample.object_mass_multiplier * obj_sample.mass_multiplier
```

This composition must be documented clearly. DR provides cross-episode
variation while object perturbation provides within-grasp uncertainty.

### 6. Physics Thread Integration

In `PhysicsThreadEnvMixin`, at the object setup point (after
`_place_object()` or equivalent):

```python
if self._object_perturbation_enabled:
    sample = self._object_perturbation_sampler.sample(intensity)
    apply_object_perturbation(sample, self.model, self.data, self._object_body_id)
    log_event("object_perturbation_applied", sample.as_dict())
```

## Fidelity Profile Behavior

| Profile | Behavior |
|---------|----------|
| faithful | Full perturbation if enabled |
| balanced | Full perturbation if enabled |
| throughput | Position and friction only (skip mass/size/CoM) |
| optimization | Disabled |

## Physical Constraints

- Position offset must not place object outside grasp workspace
- Mass multiplier clamped to [0.1, 10.0] (never zero or negative)
- Size multiplier clamped to [0.5, 2.0] (extreme sizes break contact)
- Friction multiplier clamped to [0.1, 5.0]
- CoM offset clamped to 50% of object radius
- After perturbation, run `mj_forward()` to settle contacts before stepping

## Tests

Create `src/tests/test_object_perturbation.py` (~100 lines):

1. **Disabled passthrough**: no perturbation when disabled
2. **Zero intensity**: intensity=0 → all multipliers 1.0, offsets 0
3. **Position bounds**: offsets within ±max_mm
4. **Mass positivity**: mass_multiplier > 0 for all samples
5. **Size bounds**: size_multiplier within [0.5, 2.0]
6. **Determinism**: same seed → identical sample sequences
7. **Intensity scaling**: intensity=0.5 → half the offset range
8. **Backward compat**: object_noise_scale maps to intensity
9. **DR composition**: DR multiplier and perturbation compose multiplicatively
10. **MuJoCo application**: body_mass changes after apply

## Verification

```bash
python -m pytest src/tests/test_object_perturbation.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `ObjectPerturbationConfig` with per-dimension ranges
- [ ] `ObjectPerturbationSample` frozen snapshot with SE(3) pose
- [ ] `ObjectPerturbationSampler` with log-normal mass/size/friction
- [ ] `apply_object_perturbation()` modifies MuJoCo model/data
- [ ] SharedState fields replace scalar stub
- [ ] Backward compatibility with `object_noise_scale`
- [ ] DR composition documented and implemented
- [ ] All tests green, total test count

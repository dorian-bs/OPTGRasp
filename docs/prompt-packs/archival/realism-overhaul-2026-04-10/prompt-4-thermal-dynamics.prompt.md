---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, thermal, sensor, p1, temperature]
depends-on: [prompt-1-domain-randomization]
---

# Prompt 4 — Temperature-Dependent Sensor Dynamics

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/robotics/sensing/models.py` (P1 model lines 92-234,
> especially `_temperature_scale()` at 172-180),
> `src/robot_grasp/robotics/sensing/constants.py` (material profiles),
> `src/robot_grasp/config/domain_randomization.py` (from Prompt 1).

## Objective

Replace the P1 sensor's identity-scaling `_temperature_scale()` stub with
a physically motivated thermal model. Temperature affects polymer
compliance, hysteresis behavior, and saturation ceiling. This
implementation also provides the thermal coupling point that domain
randomization (Prompt 1) uses when randomizing `temperature_c`.

## Background

Soft polymer tactile sensor tips exhibit temperature-dependent behavior:
- **Young's modulus**: Polymers soften at higher temperatures. Typical
  coefficient: -0.5% to -2% per °C above reference (22°C)
- **Hysteresis loss**: Energy dissipation increases with temperature
  due to increased viscous flow. Coefficient: +0.3% to +1% per °C
- **Saturation ceiling**: Soft saturation force decreases as material
  softens. Coefficient: -0.3% to -1% per °C
- **Damping**: Viscoelastic damping increases. Coefficient: +0.5% to +1.5% per °C

Reference temperature is 22°C (lab standard). The model must be smooth,
monotonic, and physically plausible across 0°C to 50°C.

## What to Implement

### 1. Thermal Coefficients Dataclass

Create `src/robot_grasp/robotics/sensing/thermal.py` (~120 lines):

```python
@dataclass
class ThermalCoefficients:
    """Temperature sensitivity coefficients for a tip material.

    All coefficients are per-degree-Celsius relative change from T_ref.
    Positive means the property increases with temperature.
    """

    reference_temperature_c: float = 22.0
    young_modulus_coeff: float = -0.012    # -1.2% per °C (softening)
    hysteresis_loss_coeff: float = +0.006  # +0.6% per °C (more lossy)
    saturation_ceiling_coeff: float = -0.006  # -0.6% per °C (lower ceiling)
    damping_coeff: float = +0.010          # +1.0% per °C (more damping)
```

### 2. Per-Material Thermal Profiles

```python
THERMAL_COEFFICIENTS_BY_MATERIAL: dict[str, ThermalCoefficients] = {
    "balanced": ThermalCoefficients(),  # default
    "passive_structural": ThermalCoefficients(
        young_modulus_coeff=-0.008,     # stiffer materials less sensitive
        hysteresis_loss_coeff=+0.004,
        saturation_ceiling_coeff=-0.004,
        damping_coeff=+0.007,
    ),
    "force_tracking": ThermalCoefficients(
        young_modulus_coeff=-0.006,     # stiffest — least thermal sensitivity
        hysteresis_loss_coeff=+0.003,
        saturation_ceiling_coeff=-0.003,
        damping_coeff=+0.005,
    ),
    "soft_biomimetic": ThermalCoefficients(
        young_modulus_coeff=-0.018,     # softest — most temperature dependent
        hysteresis_loss_coeff=+0.009,
        saturation_ceiling_coeff=-0.009,
        damping_coeff=+0.015,
    ),
    "human_touch": ThermalCoefficients(
        young_modulus_coeff=-0.020,     # bio-mimetic — high sensitivity
        hysteresis_loss_coeff=+0.010,
        saturation_ceiling_coeff=-0.010,
        damping_coeff=+0.018,
    ),
}
```

### 3. Thermal Scaling Functions

```python
def thermal_scale_factor(
    nominal_value: float,
    temperature_c: float,
    coeff_per_c: float,
    reference_c: float = 22.0,
    clamp_range: tuple[float, float] = (0.3, 3.0),
) -> float:
    """Compute temperature-scaled value using exponential model.

    Uses exp(coeff * delta_T) for smooth, monotonic, always-positive scaling.
    Clamped to [clamp_range] to prevent physically implausible extremes.

    Returns:
        Scaled value: nominal_value * exp(coeff * (T - T_ref))
    """
    delta_t = temperature_c - reference_c
    scale = math.exp(coeff_per_c * delta_t)
    scale = max(clamp_range[0], min(clamp_range[1], scale))
    return nominal_value * scale


def compute_thermal_adjustments(
    temperature_c: float,
    material_profile: str,
) -> dict[str, float]:
    """Compute all thermal scale factors for a given temperature and material.

    Returns dict with keys: young_modulus_scale, hysteresis_loss_scale,
    saturation_ceiling_scale, damping_scale. All are multiplicative factors
    (1.0 = no change from nominal).
    """
```

### 4. P1 Model Integration

Replace the identity stub in `PassiveMechanicalSensor._temperature_scale()`
at `models.py:172-180`:

**Current (stub):**
```python
def _temperature_scale(self, context: dict) -> float:
    temperature_c = float(context.get("temperature_c", 22.0))
    # Phase 2.7: thermal coupling placeholder
    return 1.0
```

**New implementation:**
```python
def _temperature_scale(self, context: dict) -> float:
    """Compute temperature-dependent compliance scale for P1 sensor.

    Uses exponential thermal model from sensing.thermal module.
    Returns multiplicative factor applied to the compliance alpha.
    """
    temperature_c = float(context.get("temperature_c", 22.0))
    material = str(context.get("tip_material_profile", "balanced"))
    adjustments = compute_thermal_adjustments(temperature_c, material)
    return float(adjustments["young_modulus_scale"])
```

Additionally, integrate thermal scaling into:
- **Hysteresis alpha**: Scale `hysteresis_loss_fraction` by
  `adjustments["hysteresis_loss_scale"]` in the unloading path
- **Saturation ceiling**: Scale `saturation_ceiling_n` by
  `adjustments["saturation_ceiling_scale"]`
- **Damping**: Scale the compliance alpha denominator by
  `adjustments["damping_scale"]`

### 5. N1 Model Thermal Consideration

For N1 (analytical pneumatic), temperature affects air compressibility
and membrane stiffness. Add a lighter thermal model:

```python
# In N1 forward model, scale stiffness:
if temperature_c != 22.0:
    stiffness_scale = thermal_scale_factor(
        1.0, temperature_c, -0.005, 22.0  # pneumatic membranes less sensitive
    )
    effective_stiffness = nominal_stiffness * stiffness_scale
```

This is optional (stretch goal) since N1 pneumatic membranes are less
temperature-sensitive than polymer P1 tips.

### 6. Domain Randomization Integration

Temperature is a domain-randomizable parameter (from Prompt 1). The
`temperature_range` in `DomainRandomizationConfig` feeds into the sensor
context as `temperature_c`, which this thermal model consumes. No
additional wiring needed — just ensure the `temperature_c` field flows
through the sensor context dict.

## Fidelity Profile Behavior

| Profile | Behavior |
|---------|----------|
| faithful | Full thermal model |
| balanced | Full thermal model |
| throughput | Simplified (Young's modulus scale only) |
| optimization | Disabled (identity scaling, T=22°C) |

## Physical Constraints

- Exponential model: always positive, smooth, monotonic
- Clamped to [0.3, 3.0] multiplier to prevent implausible extremes
- Valid temperature range: 0°C to 50°C (outside this, materials behave
  non-linearly in ways not captured by the linear coefficient model)
- At reference temperature (22°C), all scale factors must be exactly 1.0

## Tests

Create `src/tests/test_thermal_dynamics.py` (~100 lines):

1. **Reference temperature identity**: T=22°C → all scales = 1.0
2. **Softening at high T**: T=42°C → young_modulus_scale < 1.0
3. **Stiffening at low T**: T=2°C → young_modulus_scale > 1.0
4. **Monotonicity**: higher T → lower Young's, higher hysteresis loss
5. **Clamping**: extreme T (0, 50) → scales within [0.3, 3.0]
6. **Material differentiation**: soft_biomimetic more sensitive than force_tracking
7. **P1 integration**: P1 sensor with T=35°C produces higher compliance alpha
8. **P1 hysteresis**: higher T → larger hysteresis loop area

Add to `tests/test_sensor_physics_models.py` (~30 lines):

9. **P1 thermal compliance**: Step input at T=22°C vs T=40°C, verify
   higher T produces larger compliance shift
10. **P1 thermal saturation**: saturation ceiling lower at T=40°C

## Verification

```bash
python -m pytest src/tests/test_thermal_dynamics.py -q
python -m pytest src/tests/test_sensor_physics_models.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `ThermalCoefficients` dataclass with per-material profiles
- [ ] `thermal_scale_factor()` exponential model with clamping
- [ ] `compute_thermal_adjustments()` returns all scale factors
- [ ] P1 `_temperature_scale()` replaced with real model
- [ ] P1 hysteresis and saturation thermally scaled
- [ ] (Stretch) N1 stiffness thermal scaling
- [ ] Domain randomization temperature feed-through verified
- [ ] All tests green, total test count

---
type: prompt
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, realism, P1]
---

# Prompt 2A — Passive Sensor Compliance Model (P1 Family)

## Objective

Differentiate PassiveMechanicalSensor from IdealSensor by adding a physically motivated
compliance transfer function grounded in Hardman et al. (2025) passive fingertip behavior.

## Pre-Reads

1. [shared-context.md](./shared-context.md) — full architecture and file map
2. /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md — finding F4
3. docs/simulator-usage/paper-summary-hardman-2025.md — P1/P2 passive tip behavior
4. docs/simulator-usage/sensor-modeling.md — family notes for P1

## Scope

Files to edit:
- `src/robot_grasp/robotics/sensing/models.py` (PassiveMechanicalSensor)
- `src/robot_grasp/robotics/sensing/defaults.py` (P1 defaults)
- `src/tests/test_sensor_physics_models.py` (new P1-specific tests)

Files to read but NOT edit:
- `src/robot_grasp/robotics/sensing/factory.py` (P1 construction path)

## Context: What P1 Should Model

Per Hardman 2025, passive fingertips (P1, P2) exhibit:
- High compliance (soft deformation under load)
- Non-zero hysteresis (loading vs unloading curves differ)
- Anisotropic stiffness (normal vs lateral vs outward responses vary)
- No electrical signal — force is inferred from mechanical deformation only

The P1 sensor model should capture the dominant **compliance + hysteresis** behavior
without requiring per-direction anisotropy (which depends on tip geometry and is handled
by the XML material profile).

## Required Implementation

### Step 1: Add P1 Defaults

In `defaults.py`, add:
```python
# Passive (P1) compliance model defaults
DEFAULT_P1_COMPLIANCE_M_PER_N = 3.3e-4        # ~3 mm at 10 N, ~Hardman P1 normal stiffness
DEFAULT_P1_HYSTERESIS_RATIO = 0.12             # 12% loading-unloading difference
DEFAULT_P1_RESPONSE_TAU_S = 0.015              # 15 ms creep time constant
DEFAULT_P1_FORCE_NOISE_SIGMA_RATIO = 0.005     # 0.5% of reading as baseline noise
```

Add these to `PASSIVE_SENSOR_DEFAULTS` grouped dict and to `DEFAULTS_SECTIONS`.

### Step 2: Implement PassiveMechanicalSensor Transfer Function

Replace the current pass-through `read()` with:

1. **Compliance filtering:** The reported force is filtered through a first-order lag:
   ```
   If dt is available:
       alpha = 1 - exp(-dt / tau)
       filtered = (1 - alpha) * prev_filtered + alpha * input_force
   Else:
       filtered = input_force
   ```
2. **Hysteresis:** Track loading direction (force increasing vs decreasing).
   When decreasing, reduce the effective force by `hysteresis_ratio * delta`:
   ```
   If input_force < prev_input:
       adjustment = hysteresis_ratio * (prev_input - input_force)
       filtered -= adjustment
   ```
3. **Clipping:** Apply existing `_clip_force()`.
4. **State variables:** `self._prev_filtered`, `self._prev_input`, `self._loading_direction`.

For `infer_force()`: Apply inverse compliance (simple division since compliance is linear).
Since hysteresis is path-dependent, infer_force is an approximation that returns the raw reading.

### Step 3: Constructor Updates

Add `compliance_m_per_n`, `hysteresis_ratio`, `response_tau_s`, `force_noise_sigma_ratio`
to `__init__()` with defaults from step 1.

### Step 4: Factory Integration

In `factory.py`, update the P1 branch of `build_sensor_processor()` to extract P1 params
from config and pass them to the constructor. Follow the same pattern as N1 analytical params:
```python
passive_cfg = normalized_cfg.get("passive", {})
if not isinstance(passive_cfg, Mapping):
    passive_cfg = {}
```

### Step 5: Preset Integration

In `presets.py`, add `_passive_defaults()` function (like `_analytical_defaults()`):
```python
def _passive_defaults() -> dict[str, object]:
    return {
        "compliance_m_per_n": sensor_defaults.DEFAULT_P1_COMPLIANCE_M_PER_N,
        "hysteresis_ratio": sensor_defaults.DEFAULT_P1_HYSTERESIS_RATIO,
        "response_tau_s": sensor_defaults.DEFAULT_P1_RESPONSE_TAU_S,
        "force_noise_sigma_ratio": sensor_defaults.DEFAULT_P1_FORCE_NOISE_SIGMA_RATIO,
    }
```

Wire it in `sensor_preset_for_model()` for `model == "P1"`.

## Validation

### New Tests (add to test_sensor_physics_models.py)

1. **test_p1_compliance_introduces_lag:**
   - Build P1 sensor with `response_tau_s=0.02`.
   - Apply step force from 0→1N with dt=0.002 over 20 steps.
   - Assert first reading < 0.9 N (lag present).
   - Assert final reading converges to ~1.0 N.

2. **test_p1_hysteresis_shows_loading_unloading_difference:**
   - Build P1 sensor with `hysteresis_ratio=0.15`.
   - Apply increasing force 0→2N, then decreasing 2→0N with sufficient dt.
   - Assert that unloading readings at the same input force are lower than loading readings.

3. **test_p1_passthrough_at_zero_hysteresis_zero_tau:**
   - Build P1 sensor with `hysteresis_ratio=0.0`, `response_tau_s=0.0`.
   - Assert it behaves identically to IdealSensor (backward compatibility).

4. **test_p1_reset_clears_state:**
   - Build, apply some force, reset(), verify next read starts fresh.

### Existing Test Regression
```bash
python -m pytest src/tests/test_sensor_physics_models.py src/tests/test_sensor_presets.py -q
```

## Constraints

- The P1 model must produce deterministic output for fixed seed + fixed input sequence.
- At zero hysteresis and zero tau, P1 must be identical to ideal (no regression for existing users).
- Keep the model simple (first-order dynamics only). Higher-order models can be added in future prompts.
- Do not change the factory routing logic beyond extracting the new passive_cfg dict.

## Definition of Done

- [ ] PassiveMechanicalSensor has compliance lag + hysteresis unlike IdealSensor.
- [ ] P1 defaults are in defaults.py grouped dict.
- [ ] Factory extracts passive config from normalized_cfg.
- [ ] Preset includes P1 passive defaults.
- [ ] Four new P1 tests pass.
- [ ] Zero-hysteresis zero-tau P1 == Ideal (backward compat).
- [ ] All existing sensor tests pass unchanged.

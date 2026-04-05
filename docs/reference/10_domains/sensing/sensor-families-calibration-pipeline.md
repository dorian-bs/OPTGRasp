---
type: reference
domain: sensing
status: active
updated: 2026-04-05
tags: [sensing, calibration, families, tip-xml, sim-to-real]
---

# Sensor Families and Calibration Pipeline

## Related

- [Domain References](../domains-index.md)
- [Sensor Modeling](../../../simulator-usage/sensor-modeling.md)
- [N1 Equation Sheet](./n1-equation-sheet.md)
- [Simulator Environment](../platform/simulator-environment.md)

## Why This Note Exists

The sensing layer is one of the most sim-to-real-sensitive parts of OPT. It defines how XML fingertip geometry, runtime sensor configuration, calibration defaults, and model-family-specific force inference combine into the controller-facing force signal.

This note is the broad domain map. Use the N1 note when you need the narrow mathematical contract for the analytical N1 path.

## Primary Modules

- `robot_grasp.robotics.sensing.defaults`
- `robot_grasp.robotics.sensing.presets`
- `robot_grasp.robotics.sensing.factory`
- `robot_grasp.robotics.sensing.models`
- `robot_grasp.robotics.sensing.tip_xml_library`
- `robot_grasp.robotics.sensing.utils`
- `run/model_validation/train_a2_surrogate.py`

## Core Flow

### 1. Canonicalize the requested model

The sensing defaults layer normalizes user- or XML-facing model names and infers the family (`ideal`, `P1`, `N1`, `A2`).

This is where the canonical family identity should live.

### 2. Build per-channel processor configuration

The factory layer turns the normalized model request into a concrete processor and default context.

Current families map roughly to:

- `ideal`: direct-force baseline path
- `P1`: passive mechanical proxy path
- `N1`: analytical pneumatic-style path
- `A2`: surrogate artifact path

### 3. Align XML fingertip morphology with the family

`tip_xml_library` and sensing defaults are responsible for family-aligned:

- tip geometry parameters
- material profiles
- contact defaults
- family-specific XML fragments and extra sites

This is how the physical contact surface stays aligned with the sensing model family.

### 4. Run the live sensor pipeline

At runtime the environment and sensor mixin use the active sensor processors to produce:

- per-channel raw readings
- optional noisy readings
- per-channel inferred force
- aggregate and peak force signals
- controller-facing filtered force

This is the path that ultimately feeds PID and MPC.

### 5. Preserve calibration artifacts and validation contracts

The modeled families depend on explicit artifact and coefficient contracts.

For A2 specifically, runtime expects a surrogate artifact payload and the training/validation script is the canonical producer for that artifact family.

## Usage and Extension Guidance

### Add or change a family

Use this order:

1. define canonical naming and defaults
2. add preset support
3. implement model/factory routing
4. align tip XML generation
5. add validation artifact expectations
6. add regression tests for routing, bounds, signs, and fallback behavior

### Decide where a change belongs

- calibration constants and canonical naming: `defaults.py`
- family-specific convenience presets: `presets.py`
- live processor construction: `factory.py`
- model math: `models.py`
- family-specific tip/body XML: `tip_xml_library.py`
- XML and observation helpers: `utils.py`

### Fallback philosophy

Fallback to `ideal` is allowed because the repo needs a safe baseline, but it should stay explicit and observable. It should not silently hide missing calibration work in situations where strict mode is expected.

## Guardrails

- Prefer empirically grounded behavior over idealized convenience.
- Keep saturation, sign handling, and bounds explicit.
- Keep surrogate artifact resolution deterministic relative to the repository layout.
- Preserve explicit fallback-to-ideal behavior rather than silent partial routing.
- Keep family behavior aligned with the tip XML and material/contact defaults that physically represent it.

## Primary Tests

- `src/tests/test_sensor_physics_models.py`
- `src/tests/test_sensor_presets.py`
- `src/tests/test_sensor_channel_bounds.py`
- `src/tests/test_sensor_sign_inference.py`
- `src/tests/test_sensor_global_toggles.py`
---
type: doc
status: active
updated: 2026-04-09
tags: [guide, sensor, extension]
---

> **Nav:** [Home](../index.md) / [Guides](.)
>
> [Robot Onboarding](robot-onboarding.md) | [Tuning Controllers](tuning-controllers.md) | **Adding Sensors**

# Adding Sensor Families

How to implement a new sensor family end-to-end.

## Overview

Each sensor family provides a forward model (physical input -> sensor signal) and optionally an inverse model (sensor signal -> force estimate). The factory layer routes sensor construction based on family name.

## Steps

### 1. Add family constants and canonicalization

**File:** `robotics/sensing/defaults.py`

- Add family name to `SENSOR_FAMILY_DEFAULTS` dict.
- Add canonical name mapping for any aliases.
- Define default parameters (stiffness, sensitivity, range, etc.).

### 2. Add preset support

**File:** `robotics/sensing/presets.py`

- Register preset configurations for the new family.
- Include tip geometry defaults via `TIP_GEOMETRY_DEFAULTS`.
- Provide material profile mapping via `default_tip_material_profile_for_family()`.

### 3. Implement the sensor model

**Files:** `robotics/sensing/models.py` + `robotics/sensing/factory.py`

- Create a new class inheriting from the sensor base (or implement the expected interface).
- Implement `read()` (forward model) and optionally `infer_force()` (inverse model).
- Register the family in the factory's routing logic in `factory.py`.

### 4. Add tip template

**File:** `robotics/sensing/tip_xml_library.py`

- Define the XML fingertip template for the new family.
- Include flexcomp, touch sites, and material properties.

### 5. Add physical constants and calibration

**Files:** `robotics/sensing/constants.py`, `robotics/sensing/calibration.py`, `robotics/sensing/geometry.py`

- Add any physical constants specific to the transduction mechanism.
- Add calibration data or correction factor helpers.
- Add geometry helpers if the tip shape differs.

### 6. Add tests

Create tests covering:
- Factory routing: new family name resolves to correct processor class.
- Forward model: known inputs produce expected outputs.
- Inverse model: round-trip consistency (forward then inverse recovers approximate input).
- Bounds: saturation, clipping, and deadzone behavior.
- Fallback: unknown subfamily falls back to `ideal`.
- Calibration: artifact loading and correction factor application.

### 7. Add calibration artifact/report contract

Define the expected calibration artifact format and validation report structure for the new family.

## Validation Metrics

Per family update, verify:
- Fit error vs measured curves
- Run-to-run variance (fixed seed)
- Fallback activation rate
- Runtime latency overhead

> See [Test Commands](../testing/test-commands.md) for sensor-domain validation commands.
> See [Sensor Modeling](../design/sensor-modeling.md) for sensor architecture and pipeline.
> See [N1 Equation Sheet](../reference/n1-equation-sheet.md) for reference sensor math.

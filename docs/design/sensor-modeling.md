---
type: doc
status: active
updated: 2026-05-03
tags: [sensor, n1, p1, a2, r1, d1, h1, tactile]
---

> **Nav:** [Home](../index.md) / [Design](.)
>
> [Runtime](runtime-architecture.md) | [Module Map](module-map.md) | [Control](control-system.md) | **Sensors** | [UI](ui-subsystem.md) | [Optimization](optimization-engine.md)

# Sensor Modeling

Sensor behavior must be empirically grounded while remaining stable in real-time loops.

## Sensor Families

| Family | Type | Description |
|--------|------|-------------|
| `ideal` | Baseline | Direct-force pass-through. Safe fallback for unknown models. |
| `P1` | Passive mechanical | Fingertip proxy relying on contact/material tuning. |
| `N1` | Analytical pneumatic | Quadratic voltage-depth model with stiffness/compression dynamics. |
| `A2` | Data-driven surrogate | MLP neural network from NPZ artifact. Maps (x, y, depth) to signal vector. |
| `R1` | Piezoresistive (FSR) | Force-sensitive resistor with power-law R(F), voltage-divider readout, optional hysteresis. |
| `D1` | Piezoelectric (PVDF) | Charge-mode element with RC high-pass discharge — responds to dF/dt, blind to static load. |
| `H1` | Hall-effect magnetic | Magnetic dipole displaced by elastomer compression, multi-axis (Bx, By, Bz) Hall voltages. |

Unknown model names safely fall back to `ideal`. Family routing is normalized and explicit in the factory layer.

Optimization uses a separate [Manufacturing Cost Model](../reference/manufacturing-cost-model.md)
to score sensor-family and noise-quality choices. That cost reference is about
search trade-offs, not about the forward physics documented here.

Concrete model classes live one-per-file under `robot_grasp/robotics/sensing/models/` (`_base.py`, `ideal.py`, `passive_p1.py`, `pneumatic_n1.py`, `surrogate_a2.py`, `resistive_r1.py`, `piezoelectric_d1.py`, `hall_h1.py`). The package `__init__.py` re-exports the canonical public surface.

## Soft-Touch Routing Policy

Every non-`ideal` family **except H1** is routed through the modeled contact "tip-peak" force in the simulator (`robot_grasp.simulator.pinch_task.PinchTaskEnv._is_modeled_soft_touch_sensor`). Only `ideal` and `H1` receive the raw MuJoCo touch reading verbatim. This guarantees that `P1`, `N1`, `A2`, `R1`, and `D1` see the same compliant-contact force used by the controller's tip-peak estimator, rather than the bare ideal force.

**Why H1 is excluded:** H1's forward model contains an internal elastomer compliance stage (`compression = F / k_elast → z-displacement → dipole field`). Feeding it `effective_contact_force_n` — which itself is derived from contact mechanics — would compound two independent compliance models and produce voltages that cannot be faithfully inverted back. H1 therefore receives `raw_scalar` (the raw MuJoCo touch sensor value) so its own mechanical model is the sole transduction path.

## Forward/Inverse Parity Contract

For each non-trivial family, `infer_force(read(F))` must reconstruct the applied force `F` within a documented tolerance. The contract is exercised by `src/tests/test_sensor_roundtrip_fidelity.py`. D1 is an explicit exception — its high-pass physics make true static-force recovery impossible — so the test instead asserts the documented behavior: tracking during the dynamic phase and decay during sustained static contact.

## Sensor Pipeline

1. **Canonicalize** the requested model via sensing defaults (normalize name, infer family).
2. **Build processor** via factory from normalized model + default context.
3. **Align XML** fingertip morphology with family (tip geometry, material profiles, contact defaults).
4. **Run live pipeline:** per-channel raw readings -> optional noise -> inferred force -> aggregate/peak signals -> filtered controller-facing force.

## Family Details

### P1 (Passive Mechanical)
Real passive mechanical sensor with compliance, hysteresis, and saturation dynamics. Implements `PassiveMechanicalSensor` in `sensing/models.py`.

**Forward model:** Applies compliance transfer function with configurable stiffness, then saturation clipping and asymmetric hysteresis (loading/unloading paths differ).

**Inverse model:** algebraic inversion of the same chain. Given the previous filter output `s_prev` and current reading `s`:

$$\hat{F}_\text{filtered} = (s - (1 - \alpha) \cdot s_\text{prev}) / \alpha$$

with the loading/unloading branch of $\alpha$ selected from $\text{sign}(s - s_\text{prev})$. The soft-saturation step is then inverted via $\text{atanh}$ (clamped to avoid singularities), and the temperature scale is divided out.

**Temperature context:** Defined but currently unused (placeholder for future thermal coupling).

Constants and material profiles live in `sensing/constants.py`; calibration helpers in `sensing/calibration.py`.

### N1 (Analytical Pneumatic)
Polynomial voltage-depth response. Bounded deadzone and voltage-range controls.

**Forward model (ADC path):**

$$V_i(t) = c_0 + c_1 d_i(t) + c_2 d_i(t)^2$$

Optional clamp to $[V_{\min}, V_{\max}]$.

**Inverse model (force path):**

If $|c_2| \approx 0$: $\hat{d} = (V - c_0) / c_1$

Otherwise solve quadratic, take smallest non-negative root.

Force: $F_i(t) = \max(0, k_i \hat{d}_i(t))$, with deadzone gating and sign multiplication.

**Multi-channel aggregation:**
- 1 channel: direct value.
- 2 channels: blend mean and max based on imbalance.
- 3+ channels: weighted blend of lower quantile (0.65) and mean (0.35).

**Filtered controller-facing force:** Contact hysteresis on peak force (enter > 0.08, exit < 0.04). Adaptive alpha (0.35 in contact, 0.12 out). Outside-contact deadband at 0.015.

Full equation reference: [N1 Equation Sheet](../reference/n1-equation-sheet.md)

### A2 (Surrogate)
Uses exported NPZ artifact with selected channels + MLP weights/biases. Training entrypoint: `run/model_validation/train_a2_surrogate.py`.

**Forward model:** MLP maps `(x, y, depth)` to signal vector with tanh hidden activations.

**Inverse model (optional):** A separate MLP stored in the same NPZ artifact under `inverse_weights_0`, `inverse_biases_0`, etc. Maps signal vector back to a scalar force estimate using ReLU hidden activations (final layer linear). Output is clamped to `[0, max_force_n]`. When inverse weights are absent, `infer_force()` falls back to the last applied force recorded during `read()`.

### R1 (Piezoresistive FSR)
Force-sensitive resistor whose bulk resistance follows a power law in applied force, read out via a fixed voltage divider. Implements `PiezoresistiveSensor` in `models/resistive_r1.py`.

**Resistance model:**

$$R(F) = R_0 \,/\, \left(1 + (F / F_\text{ref})^{\alpha}\right)$$

**Divider voltage:**

$$V = V_\text{cc} \cdot R_\text{fixed} \,/\, (R_\text{fixed} + R(F))$$

**Inverse model:** algebraic — solve the divider for $R(F)$, then invert the power law using the same loading/unloading exponent selected by the latest forward sample.

Optional unloading hysteresis (fraction of last peak voltage) and white voltage noise. Saturation clamps to `max_voltage_v`. Reference: [Wikipedia — Force-sensing resistor](https://en.wikipedia.org/wiki/Force-sensing_resistor).

### D1 (Piezoelectric)
Charge-generating element (PVDF or PZT) bled through finite input impedance — first-order high-pass dynamics. Static force is unrecoverable. Implements `PiezoelectricSensor` in `models/piezoelectric_d1.py`.

**Sensitivity:** $S = d_{33} \cdot n / C_s$ (V/N), with $\tau = R_i \cdot C_s$.

**Discrete update (backward Euler):**

$$V_{k+1} = (V_k + S \cdot \Delta F) \,/\, (1 + \Delta t / \tau)$$

**Inverse model (rate-based):** the discrete forward update is inverted at each step to recover $\Delta F$ from the measured voltages:

$$\Delta F_k \approx (V_{k+1} \cdot (1 + \Delta t / \tau) - V_k) / S$$

A bounded leaky integrator with time constant `integrator_leak_tau_s` accumulates $\Delta F_k$ into the force estimate returned by `infer_force`. The estimate **tracks the applied force during dynamic phases and decays toward zero during sustained static contact** — this is the documented and physically faithful static-blindness behavior of a charge-mode piezoelectric sensor. Controllers that need an absolute static force should not rely on D1 alone.

Reference: [Wikipedia — Piezoelectric sensor](https://en.wikipedia.org/wiki/Piezoelectric_sensor).

### H1 (Hall-effect Magnetic)
Permanent magnet embedded in compliant elastomer, displaced toward a Hall sensor by contact compression. The full magnetic dipole field couples normal and lateral force into a 3-axis voltage vector. Implements `HallEffectSensor` in `models/hall_h1.py`.

**Geometry:** axial gap $z = z_0 - F / k_\text{elast}$; lateral offset $(x, y)$ from contact XY scaled by lateral compliance.

**Dipole field at Hall element:**

$$B_x = \frac{\mu_0 m}{4\pi} \cdot \frac{3 x z}{r^5}, \quad B_y = \frac{\mu_0 m}{4\pi} \cdot \frac{3 y z}{r^5}, \quad B_z = \frac{\mu_0 m}{4\pi} \cdot \frac{3 z^2 - r^2}{r^5}$$

with $r = \sqrt{x^2 + y^2 + z^2}$.

**Hall voltages:** $V_i = k_\text{hall} \cdot B_i$ for each axis. Scalar `read()` returns $V_z$; `signal_vector()` returns the full $(V_x, V_y, V_z)$.

**Inverse model:** assumes axial-only contact; inverts the on-axis $B_z(z)$ relation to recover $z$, then $F = k_\text{elast} (z_0 - z)$. Lateral shear information present in $V_x, V_y$ is **not** consumed by `infer_force` — callers that need shear must read the full $(V_x, V_y, V_z)$ vector via `signal_vector` and post-process it externally.

**Fallback:** missing `contact_xy` in context collapses to single-axis $B_z$ with a debug log — never silent zero.

Reference: [Wikipedia — Hall effect sensor](https://en.wikipedia.org/wiki/Hall_effect_sensor), [Magnetic dipole](https://en.wikipedia.org/wiki/Magnetic_dipole).

## Sign Conventions

Force sign conventions differ between model families and robot configurations. Sign inference is in `robotics/sensing/sign_inference.py`.

**Gripper force sign** (`infer_gripper_force_sign`): Read from XML custom numeric fields (`gripper_force_sign`, `force_control_sign`, `force_sign`). Falls back to distal geometry Z-direction heuristic.

**Per-sensor signs** (`infer_sensor_force_signs`): Hierarchical — global sign -> modality sign (tactile, torque, tendon) -> per-channel override via `sensor_sign_{name}` custom numeric. Returns a dict mapping sensor names to sign multipliers.

**Warning:** Always check this file and the XML custom numerics before modifying inference paths. Incorrect signs cause silent control inversion.

## Tip Material Profiles

`TIP_MATERIAL_PROFILE_PARAMS` is the canonical profile map. Includes material properties (young, damping, poisson) plus contact defaults (friction, conaffinity). Use `tip_material_profile` only — legacy field names are removed.

Key helpers:
- `canonical_tip_material_profile(name)`
- `default_tip_material_profile_for_family(family)`
- `tip_contact_params_for_material_profile(profile_name)`

## Sensor Context

Each tactile site receives a list of `FingertipContactSample` manifolds (one per distinct contact cluster on the tip), built once per sim step in `simulator/contact_analysis.collect_fingertip_samples`. The strongest manifold becomes the "primary" context (`compression_depth_m`, `tangent_force_n`, `surface_xy`) for sensors and the controller; the full manifold list is exposed under `ctx["contact_manifolds"]` and published per-channel for the UI.

Penetration depth is computed along the fingertip-surface normal: `d = max(0, -contact.dist) * |n_contact · n_tip|`, so grazing tangential contacts no longer over-state depth. Tip normals come from `geometry.tip_normal_at_local()` (radial in the cylinder, sphere-radial on hemispherical caps).

Multi-contact rule: contacts on opposite sides of the same tip emit two manifolds (clustered by surface-XY proximity ≤ 0.4 × tip_radius). Earlier force-weighted XY aggregation that collapsed antagonist contacts to ~(0,0) has been removed.

No-contact gate: distance > 0.03 m = no contact. N1's depth-from-force fallback ($d = F / k$) lives in the N1 processor.

## Fallback Philosophy

Fallback to `ideal` is allowed as a safe baseline but must stay explicit and observable. It should not silently hide missing calibration in strict-mode flows (optimization, headless).

> See [Test Commands](../testing/test-commands.md) for sensor-domain validation commands.
> See [Adding Sensor Families](../guides/adding-sensor-families.md) for implementing new sensor types.
> See [Force-Response Validation](../guides/force-response-validation.md) for comparison against experimental data.
> See [Manufacturing Cost Model](../reference/manufacturing-cost-model.md) for optimization-side family and noise costs.

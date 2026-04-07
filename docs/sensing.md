# Sensor Modeling

Sensor behavior must be empirically grounded while remaining stable in real-time loops.

## Sensor Families

| Family | Type | Description |
|--------|------|-------------|
| `ideal` | Baseline | Direct-force pass-through. Safe fallback for unknown models. |
| `P1` | Passive mechanical | Fingertip proxy relying on contact/material tuning. |
| `N1` | Analytical pneumatic | Quadratic voltage-depth model with stiffness/compression dynamics. |
| `A2` | Data-driven surrogate | MLP neural network from NPZ artifact. Maps (x, y, depth) to signal vector. |

Unknown model names safely fall back to `ideal`. Family routing is normalized and explicit in the factory layer.

## Sensor Pipeline

1. **Canonicalize** the requested model via sensing defaults (normalize name, infer family).
2. **Build processor** via factory from normalized model + default context.
3. **Align XML** fingertip morphology with family (tip geometry, material profiles, contact defaults).
4. **Run live pipeline:** per-channel raw readings -> optional noise -> inferred force -> aggregate/peak signals -> filtered controller-facing force.

## Family Details

### P1 (Passive Mechanical)
Real passive mechanical sensor with compliance, hysteresis, and saturation dynamics. Implements `PassiveMechanicalSensor` in `sensing/models.py`.

**Forward model:** Applies compliance transfer function with configurable stiffness, then saturation clipping and asymmetric hysteresis (loading/unloading paths differ).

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

Full equation reference: [docs/n1-equations.md](n1-equations.md)

### A2 (Surrogate)
Uses exported NPZ artifact with selected channels + MLP weights/biases. Training entrypoint: `run/model_validation/train_a2_surrogate.py`.

**Forward model:** MLP maps `(x, y, depth)` to signal vector with tanh hidden activations.

**Inverse model (optional):** A separate MLP stored in the same NPZ artifact under `inverse_weights_0`, `inverse_biases_0`, etc. Maps signal vector back to a scalar force estimate using ReLU hidden activations (final layer linear). Output is clamped to `[0, max_force_n]`. When inverse weights are absent, `infer_force()` falls back to the last applied force recorded during `read()`.

## Sign Conventions

Force sign conventions differ between model families and robot configurations. Sign inference is in `robotics/sensing/sign_inference.py`.

**Gripper force sign** (`infer_gripper_force_sign`): Read from XML custom numeric fields (`gripper_force_sign`, `force_control_sign`, `force_sign`). Falls back to distal geometry Z-direction heuristic.

**Per-sensor signs** (`infer_sensor_force_signs`): Hierarchical — global sign → modality sign (tactile, torque, tendon) → per-channel override via `sensor_sign_{name}` custom numeric. Returns a dict mapping sensor names to sign multipliers.

**Warning:** Always check this file and the XML custom numerics before modifying inference paths. Incorrect signs cause silent control inversion.

## Adding a New Family

1. Add family constants and canonicalization in `sensing/defaults.py`.
2. Add preset support in `sensing/presets.py`.
3. Implement processor/model in `sensing/models.py` + `sensing/factory.py`.
4. Add tip template in `sensing/tip_xml_library.py`.
5. Add tests for routing, bounds, and fallback behavior.
6. Add calibration artifact/report contract.

## Tip Material Profiles

`TIP_MATERIAL_PROFILE_PARAMS` is the canonical profile map. Includes material properties (young, damping, poisson) plus contact defaults (friction, conaffinity). Use `tip_material_profile` only -- legacy field names are removed.

Key helpers:
- `canonical_tip_material_profile(name)`
- `default_tip_material_profile_for_family(family)`
- `tip_contact_params_for_material_profile(profile_name)`

## Sensor Context

Each tactile site gets nearest-contact context: contact XY, force proxy, compression depth, surface projection for A2 coordinates.

No-contact gate: distance > 0.03m = no contact. Depth from penetration when available, otherwise $d = F / k$.

## Fallback Philosophy

Fallback to `ideal` is allowed as a safe baseline but must stay explicit and observable. It should not silently hide missing calibration in strict-mode flows (optimization, headless).

## Quality Gates

```bash
python -m pytest \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_channel_bounds.py \
  src/tests/test_sensor_sign_inference.py \
  src/tests/test_sensor_global_toggles.py -q
```

Validation metrics per family update: fit error vs measured curves, run-to-run variance (fixed seed), fallback activation rate, runtime latency overhead.

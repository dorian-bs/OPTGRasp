---
type: reference
status: frozen
updated: 2026-04-09
tags: [n1, equations, sensor, reference]
---

> **Nav:** [Home](../index.md) / [Reference](.)
>
> [Parameter Ranges](parameter-ranges.md) | [Troubleshooting](troubleshooting.md) | **N1 Equations** | [Hardman 2025](paper-hardman-2025.md)

# N1 Equation Sheet

Mathematical contract for the N1 analytical pneumatic sensing family.

## Symbols

| Symbol | Meaning |
|--------|---------|
| $t$ | Simulation time |
| $i$ | Tactile channel index |
| $r_i(t)$ | Raw MuJoCo tactile scalar |
| $d_i(t)$ | Estimated compression depth |
| $V_i(t)$ | N1 modeled ADC-like output |
| $F_i(t)$ | Inferred force from inversion |
| $s_i$ | Runtime sign multiplier |
| $k_i$ | Stiffness (N/m) |

## Contact Context and Depth

Nearest-contact context is associated to each tactile site.

**No-contact gate:**

$$\text{if distance} > 0.03\,\text{m} \Rightarrow \text{no-contact}$$

**Depth from penetration:**

$$d_i(t) = \max(0, \text{penetration\_depth}_i(t))$$

**Fallback depth (when penetration unavailable):**

$$d_i(t) = \frac{\max(F_{n,i}(t), r_i(t))}{k_i}$$

## Forward Model (ADC Path)

$$V_i(t) = c_{0,i} + c_{1,i} d_i(t) + c_{2,i} d_i(t)^2$$

Optional clamp: $V_i(t) = \operatorname{clip}(V_i(t), V_{\min,i}, V_{\max,i})$

## Inverse Model (Force Path)

If $|c_{2,i}| \approx 0$:

$$\hat d_i(t) = \frac{V_i(t) - c_{0,i}}{c_{1,i}}$$

Otherwise solve:

$$c_{2,i} d^2 + c_{1,i} d + (c_{0,i} - V_i(t)) = 0$$

Take the smallest non-negative real root.

**Force estimate:**

$$F_i(t) = \max(0, k_i \hat d_i(t))$$

**Deadzone and sign:**

$$F_i(t) = 0 \;\text{if}\; F_i(t) \le \text{deadzone}_i$$

$$F_{i,\text{signed}}(t) = s_i F_i(t)$$

## Multi-Channel Aggregation

**1 channel:** use directly.

**2 channels:**

$$F_{\text{avg}} = \operatorname{mean}(F_{i,\text{signed}})$$

$$F_{\max} = \max(F_{i,\text{signed}}),\quad F_{\min} = \min(F_{i,\text{signed}})$$

$$\text{blend} = \operatorname{clip}(|F_{\max} - F_{\min}| / 1.2, \; 0, \; 1)$$

$$F_{\text{raw,agg}}(t) = \text{blend} \cdot F_{\max} + (1 - \text{blend}) \cdot F_{\text{avg}}$$

**3+ channels:**

$$F_{\text{raw,agg}}(t) = 0.65 \cdot Q_{25}(F_{i,\text{signed}}) + 0.35 \cdot \operatorname{mean}(F_{i,\text{signed}})$$

where $Q_{25}$ denotes the 25th percentile (first quartile) of the channel force values. This biases the aggregate toward the lower-force channels, providing robustness against outlier spikes from individual taxels.

**Peak channel force:**

$$F_{\text{raw,peak}}(t) = \max_i |F_{i,\text{signed}}(t)|$$

## Filtered Controller-Facing Force

**Contact hysteresis (from peak force):**
- Enter contact if $F_{\text{raw,peak}} > 0.08$
- Exit contact if $F_{\text{raw,peak}} < 0.04$

**Filter coefficient:**
- $\alpha = 0.35$ in contact
- $\alpha = 0.12$ out of contact

**Filter update:**

$$F_{\text{filt}}(t) = \alpha \, F_{\text{raw,agg}}(t) + (1 - \alpha) \, F_{\text{filt}}(t - \Delta t)$$

**Outside-contact deadband:**

$$F_{\text{filt}}(t) = 0 \;\text{if}\; |F_{\text{filt}}(t)| < 0.015 \;\text{and not in contact}$$

## UI Curve Mapping

| Curve | Value |
|-------|-------|
| Force filtered | $F_{\text{filt}}(t)$ |
| Force raw aggregate | $F_{\text{raw,agg}}(t)$ |
| Force raw peak | $F_{\text{raw,peak}}(t)$ |
| Force ideal | Aggregate of signed raw tactile channels |
| Per-channel ADC | $V_i(t)$ |

## Mechanics vs Sensing Roles

- **Flexcomp tip structure:** deformation mechanics and contact response.
- **Touch site:** sensing anchor and nearest-contact context source.
- **N1 model:** depth/context -> $V_i(t)$ -> inversion to $F_i(t)$ for control and plotting.

## Key Tests

- `test_sensor_physics_models.py`
- `test_sensor_channel_bounds.py`
- `test_sensor_sign_inference.py`

## Numerical Example

Consider a 2-channel N1 sensor with $c_0 = 0$, $c_1 = 100$, $c_2 = 500$, $k = 200$ N/m, deadzone = 0.005 N.

**Step 1 — Depth:** Contact at $d = 0.02$ m.

**Step 2 — Forward:** $V = 0 + 100(0.02) + 500(0.02)^2 = 2.0 + 0.2 = 2.2$

**Step 3 — Inverse:** Solve $500d^2 + 100d - 2.2 = 0 \Rightarrow d = 0.02$ m (positive root).

**Step 4 — Force:** $F = 200 \times 0.02 = 4.0$ N (above deadzone, so kept).

**Step 5 — Two-channel aggregation:** If channel forces are $[4.0, 3.2]$:
- $F_{\text{avg}} = 3.6$, $F_{\max} = 4.0$
- blend $= \text{clip}(|4.0 - 3.2| / 1.2, 0, 1) = 0.667$
- $F_{\text{agg}} = 0.667 \times 4.0 + 0.333 \times 3.6 = 3.87$ N

## See Also

> See [Sensor Modeling](../design/sensor-modeling.md) for the full sensor pipeline and family comparison.
> See [Adding Sensor Families](../guides/adding-sensor-families.md) for implementing new sensor types.

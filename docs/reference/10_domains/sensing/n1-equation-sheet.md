---
type: reference
domain: sensing
model_family: N1
status: active
updated: 2026-04-05
tags: [sensing, n1, equations, force]
---

# N1 Equation Sheet

## Related

- [Reference Home](../../00_home/opt-local-brain-home.md)
- [Domain References](../domains-index.md)
- [Sensor Modeling](../../../simulator-usage/sensor-modeling.md)
- [Sensor Families and Calibration Pipeline](./sensor-families-calibration-pipeline.md)
- [Codebase Graph Analysis](../../30_reviews/architecture/codebase-graph-analysis.md)

## Why This Note Exists

This sheet documents the narrow mathematical contract for the N1 analytical sensing family from MuJoCo contact context to controller-facing force and UI ADC curves.

Use this note when you need the N1 equations. Use the broader sensing-domain note when you need family selection, calibration, or XML-alignment context.

## Primary Modules

- `robot_grasp.robotics.sensing.models.AnalyticalPneumaticSensor`
- `robot_grasp.robotics.sensing.factory`
- `robot_grasp.ui.runtime.physics.mixins.sensor`

## Where It Sits In The Sensor Stack

N1 is one routed sensing family within the broader runtime stack:

- `ideal` provides the baseline direct-force path
- `P1` provides passive mechanical proxy behavior
- `N1` provides the analytical depth/voltage/force path documented here
- `A2` provides surrogate-artifact behavior

At runtime, the factory resolves N1 from the normalized model name, the environment constructs the processor, and the sensor mixin turns per-channel outputs into the aggregate signals used by plots and control.

## Symbols

- $t$: simulation time
- $i$: tactile channel index
- $r_i(t)$: raw MuJoCo tactile scalar
- $d_i(t)$: estimated compression depth
- $V_i(t)$: N1 modeled ADC-like output
- $F_i(t)$: inferred force from inversion
- $s_i$: runtime sign multiplier
- $k_i$: stiffness (N/m)

## Contact context and depth

Nearest-contact context is associated to each tactile site.

No-contact gate:

$$
\text{if distance} > 0.03\,\text{m} \Rightarrow \text{channel considered no-contact}
$$

Depth from penetration when present:

$$
d_i(t) = \max(0, \text{penetration\_depth}_i(t))
$$

Fallback depth when penetration is unavailable:

$$
d_i(t) = \frac{\max(F_{n,i}(t), r_i(t))}{k_i}
$$

## Forward model (ADC path)

For each channel:

$$
V_i(t) = c_{0,i} + c_{1,i} d_i(t) + c_{2,i} d_i(t)^2
$$

Optional clamp:

$$
V_i(t) = \operatorname{clip}(V_i(t), V_{\min,i}, V_{\max,i})
$$

UI ADC channel traces are $V_i(t)$.

## Inverse model (force path)

If $|c_{2,i}|$ is near zero:

$$
\hat d_i(t) = \frac{V_i(t) - c_{0,i}}{c_{1,i}}
$$

Else solve:

$$
c_{2,i} d^2 + c_{1,i} d + (c_{0,i} - V_i(t)) = 0
$$

Choose the smallest non-negative real root.

Force estimate:

$$
F_i(t) = \max(0, k_i \hat d_i(t))
$$

Deadzone and sign:

$$
F_i(t)=0\;\text{if}\;F_i(t)\le \text{deadzone}_i
$$

$$
F_{i,\text{signed}}(t) = s_i F_i(t)
$$

## Multi-channel aggregation

For active channels $S(t)$:

- $|S|=1$: use channel value directly
- $|S|=2$: blend mean and max based on imbalance
- $|S|\ge3$: weighted blend of lower quantile and mean

Two-channel blend:

$$
\begin{aligned}
F_{\text{avg}} &= \operatorname{mean}(F_{i,\text{signed}}) \\
F_{\max} &= \max(F_{i,\text{signed}}),\quad F_{\min}=\min(F_{i,\text{signed}}) \\
\text{blend} &= \operatorname{clip}(|F_{\max}-F_{\min}|/1.2, 0, 1) \\
F_{\text{raw,agg}}(t) &= \text{blend}\,F_{\max} + (1-\text{blend})F_{\text{avg}}
\end{aligned}
$$

For three or more channels:

$$
F_{\text{raw,agg}}(t)=0.65\,Q_{25}(F_{i,\text{signed}})+0.35\,\operatorname{mean}(F_{i,\text{signed}})
$$

Peak channel force:

$$
F_{\text{raw,peak}}(t)=\max_i |F_{i,\text{signed}}(t)|
$$

## Filtered controller-facing force

Contact hysteresis from peak force:

- enter contact if $F_{\text{raw,peak}}>0.08$
- exit contact if $F_{\text{raw,peak}}<0.04$

Filter coefficient:

- $\alpha=0.35$ in contact
- $\alpha=0.12$ out of contact

Filter update:

$$
F_{\text{filt}}(t)=\alpha F_{\text{raw,agg}}(t)+(1-\alpha)F_{\text{filt}}(t-\Delta t)
$$

Outside-contact deadband:

$$
F_{\text{filt}}(t)=0\;\text{if}\;|F_{\text{filt}}(t)|<0.015\;\text{and not in contact}
$$

## Mapping to UI curves

- force filtered: $y_{\text{force\_filtered}}(t)=F_{\text{filt}}(t)$
- force raw aggregate: $y_{\text{force\_raw\_aggregate}}(t)=F_{\text{raw,agg}}(t)$
- force raw peak: $y_{\text{force\_raw\_peak}}(t)=F_{\text{raw,peak}}(t)$
- force ideal: aggregate of signed raw tactile channels
- per-channel ADC: $y_{\text{adc},i}(t)=V_i(t)$

## Mechanics vs sensing roles

- flexcomp tip structure: deformation mechanics and contact response
- touch site: sensing anchor and nearest-contact context source
- N1 model: depth/context -> $V_i(t)$ -> inversion to $F_i(t)$ for control and plotting

## Guardrails

- Keep the N1 path aligned with the broader sensing family routing and tip XML defaults.
- Keep no-contact gating, deadzone handling, and aggregation thresholds explicit.
- Preserve controller-facing filtered force semantics when adjusting the raw channel model.

## Primary Tests

- `src/tests/test_sensor_physics_models.py`
- `src/tests/test_sensor_channel_bounds.py`
- `src/tests/test_sensor_sign_inference.py`

---
type: reference
status: active
updated: 2026-04-27
tags: [sensor, n1, p1, a2, r1, d1, h1, tactile, soft-contact, deep-dive]
---

> **Nav:** [Home](../index.md) / [Reference](.)
>
> [Parameter Ranges](parameter-ranges.md) | [N1 Equations](n1-equation-sheet.md) | **Fingertip Sensors Deep Dive** | [Troubleshooting](troubleshooting.md)

# Fingertip Sensors — Deep Dive

End-to-end explanation of every fingertip sensor model: physics, math, implementation. Also covers the **soft-contact stack** (MuJoCo vs Python) and a critical assessment of whether the sensor-side compliance math is justified.

For the canonical short reference and pipeline overview, see [Sensor Modeling](../design/sensor-modeling.md). The N1 equations are frozen in [N1 Equation Sheet](n1-equation-sheet.md).

---

## 1. Common Interface

All families inherit from `BaseSensor` (`src/robot_grasp/robotics/sensing/models/_base.py`) and expose three methods:

| Method | Role |
|--------|------|
| `read(ideal_force, dt, context)` | Forward model — true force + contact context → simulated sensor output (volts, force, scalar) |
| `infer_force(reading)` | Inverse model — sensor reading → force estimate for the controller |
| `signal_vector()` | Diagnostic / multi-axis output (always an ndarray, never `None`) |
| `reset()` | Clear internal state for a new episode |

The runtime per-step pipeline is:

```
MuJoCo contact solver
        |
        v
contact_analysis.collect_fingertip_samples()  -> context dict
        |                                        (compression_depth_m,
        |                                         contact_xy, manifolds, ...)
        v
sensor.read()       per channel  -> raw signal
        |
        v
sensor.infer_force()              -> per-channel force
        |
        v
aggregate_channel_forces()        -> raw aggregate
        |
        v
contact-hysteresis filter         -> F_filt for controller
```

---

## 2. Ideal — Pass-through Baseline

**File:** `models/ideal.py`

No physics. `read()` returns the input (optionally hard-clipped to `[min_force_n, max_force_n]`); `infer_force()` is the same. Stateless.

**Purpose:** safe fallback when a model name fails to resolve, and the realism reference curve in the UI.

---

## 3. P1 — Passive Mechanical Elastomer

**File:** `models/passive_p1.py`

### Physics
A passive rubber/silicone fingertip behaves like a first-order viscoelastic system. Loading is stiffer than unloading (energy dissipates as heat → loop area). At high force the material soft-saturates (collagen-like fiber lock-up).

### Math

**Compliance filter** — coefficient derived from Young's modulus and contact frequency:

$$\alpha = \frac{E}{E + E_\text{ref}/(f/f_\text{ref})}$$

$$F_\text{sensed} = \alpha\,F_\text{applied} + (1-\alpha)\,F_\text{prev,sensed}$$

**Hysteresis** — when unloading (`F_new < F_prev`):

$$\alpha_\text{eff} = \alpha\,(1-h)$$

so the unloading path lags more than loading → enclosed loop.

**Soft saturation** — smooth `tanh` clamp at material-dependent ceiling $F_\text{sat}$:

$$F = F_\text{sat}\tanh(F/F_\text{sat})$$

Differentiable, unlike a hard clip — important for any gradient-based identification.

### Implementation
- `_compliance_alpha_cached` precomputed in `__init__`.
- State held in `_prev_force` and `_prev_sensed`; `reset()` zeros both.
- `infer_force()` is a near pass-through (no analytic loop inversion — fine because P1 outputs are already in newtons).
- Temperature scaling currently identity (placeholder for thermal coupling).

---

## 4. N1 — Analytical Pneumatic

**Files:** `models/pneumatic_n1.py` · math frozen in [N1 Equation Sheet](n1-equation-sheet.md)

### Physics
Sealed pneumatic / capacitive transducer where compression depth $d$ deforms a chamber, producing an ADC voltage that is approximately quadratic in depth. Per-channel signal is a **voltage**, so calibration error and aggregation logic are explicit.

### Forward model

$$V = c_0 + c_1 d + c_2 d^2,\quad V \in [V_\min, V_\max]$$

The depth fed in is a blend between *force-derived* $d_F = F/k$ and *geometry-derived* depth (penetration measured by `contact_analysis`):

$$d_\text{target} = \beta\,d_F + (1-\beta)\,\min(d_\text{ctx},\;c\cdot d_F)$$

where $c$ is `depth_force_consistency_ratio` (caps how much geometry can disagree with force).

**First-order depth dynamics** (membrane / air response) with timestep $\Delta t$:

$$\alpha = 1 - e^{-\Delta t/\tau},\quad d_k = (1-\alpha)\,d_{k-1} + \alpha\,d_\text{target}$$

### Inverse model
Solve the quadratic:

$$c_2 d^2 + c_1 d + (c_0 - V) = 0$$

Take the smallest non-negative root (`pneumatic_n1.py:172-182`). Linear fallback when $|c_2| < 10^{-12}$. Then $F = \max(0, k\hat d)$, gated by `force_deadzone_n`.

### Multi-channel aggregation (`aggregate_channel_forces`, line 200)

| Channels | Rule |
|----------|------|
| 1 | pass-through |
| 2 | $\beta = \text{clip}(\lvert F_\max - F_\min\rvert/1.2,\,0,\,1)$, $F_\text{agg} = \beta F_\max + (1-\beta)F_\text{avg}$ |
| 3+ | $F_\text{agg} = 0.65\,Q_{25} + 0.35\,\text{mean}$ |

The 2-channel rule trusts the max when channels disagree (asymmetric contact) and trusts the mean when they agree. The 3+ rule biases toward the lower quartile for outlier-spike robustness.

### Controller-facing filter (downstream)
- Contact hysteresis: enter > 0.08 N, exit < 0.04 N.
- Adaptive EMA: $\alpha = 0.35$ in contact, $0.12$ out.
- Out-of-contact deadband at 0.015 N.

This is what the PID/MPC actually consumes.

---

## 5. A2 — Data-driven MLP Surrogate

**File:** `models/surrogate_a2.py`

### Physics
None analytic — replaces the forward physics with a neural net trained from real measurements (or FEM data). Input features are the contact geometry $(x, y, d)$; output is a learned signal vector that mimics the real device (e.g., taxel array readings).

### Forward MLP
Loaded from an NPZ artifact (`weights_0/biases_0`, …, `weights_L/biases_L`). `tanh` on hidden layers, linear output. Inputs normalised to $x/L_{xy}$, $y/L_{xy}$, $d/L_d$. Output scaled by `output_scale`. Returned scalar uses L2-norm, mean-abs, or max-abs reduction (configurable via `scalar_mode`).

### Inverse MLP (optional)
Stored in the same NPZ as `inverse_weights_*`, `inverse_biases_*`. ReLU hidden, linear output, mapping signal vector → scalar force, clamped to $[0, F_\max]$. When absent, `infer_force()` falls back to the cached last applied force from `read()` — explicit, not silent.

### Fallback signal generator (no artifact)
Deterministic sinusoidal pattern in $(x,y,d)$ (lines 195-199) — system never silently zeros.

Training entrypoint: `run/model_validation/train_a2_surrogate.py`.

---

## 6. R1 — Piezoresistive (FSR)

**File:** `models/resistive_r1.py`

### Physics
Force-sensing resistor — quantum-tunneling conductive polymer between two electrodes. Resistance falls as force rises (more conductive paths form). Read out by a fixed-resistor voltage divider against $V_\text{cc}$.

### Forward

$$R(F) = \frac{R_0}{1 + (F/F_\text{ref})^\alpha},\qquad V = V_\text{cc}\,\frac{R_\text{fixed}}{R_\text{fixed} + R(F)}$$

`alpha` is the empirically-fit exponent (~0.7–1.0 for commercial FSRs). Hysteresis: on the unloading branch, $\alpha$ is reduced by `hysteresis_fraction` (5–15 % per commercial datasheets). White Gaussian noise added post-divider.

### Inverse
Algebraic — solve the divider, then invert the power law:

$$R(F) = R_\text{fixed}\!\left(\tfrac{V_\text{cc}}{V} - 1\right),\quad F = F_\text{ref}\!\left(\tfrac{R_0}{R(F)}-1\right)^{1/\alpha}$$

Voltage clamped just below $V_\text{cc}$ to prevent rail-saturation blow-up → finite-but-large force, mirroring real ADC behaviour.

---

## 7. D1 — Piezoelectric (PVDF / PZT)

**File:** `models/piezoelectric_d1.py`

### Physics
A piezoelectric crystal generates charge $Q = d_{33} F n$ proportional to applied force ($n$ = stack count). The crystal is a capacitor $C_s$; bias resistance $R_i$ bleeds the charge → equivalent circuit is a high-pass filter:

$$\frac{dV}{dt} + \frac{V}{\tau} = \frac{d_{33} n}{C_s}\,\frac{dF}{dt},\qquad \tau = R_i C_s$$

**Crucial property:** static force is unobservable — voltage decays toward zero with time constant $\tau$ even under constant load. Only dynamic ($\dot F$) events register.

### Discrete update (backward Euler)

$$V_{k+1} = \frac{V_k + g\,(F_{k+1} - F_k)}{1 + \Delta t/\tau},\quad g = \frac{d_{33} n}{C_s}\;[\text{V/N}]$$

Engineering units (pC/N, nF, GΩ) converted to SI in `__init__`.

### Inverse
Cannot algebraically invert (information-theoretic limit). `infer_force()` returns a **leaky integrator** updated inside `read()`:

$$\hat F_{k+1} = e^{-\Delta t/\tau_\text{leak}}\hat F_k + (1-e^{-\Delta t/\tau_\text{leak}})F_k$$

Treat as a decaying-confidence estimate.

---

## 8. H1 — Hall-effect Magnetic

**File:** `models/hall_h1.py`

### Physics
Permanent magnet embedded in compliant elastomer; fixed Hall element at the origin. Contact compresses the elastomer → magnet moves → field at the Hall sensor changes. Multi-axis: normal force compresses ($z$), shear force translates ($x, y$); a 3-axis Hall element decodes both.

### Geometry mapping
- $z = z_0 + d$, with $d = F_\text{normal}/k_\text{elast}$.
- $(x, y) = (\text{shear}_x, \text{shear}_y)/k_\text{lateral}$.

### Magnetic dipole field
At origin, magnet at $(x,y,z)$, moment along $z$:

$$\mathbf B = \frac{\mu_0 m}{4\pi r^5}\begin{pmatrix} 3xz \\ 3yz \\ 3z^2 - r^2 \end{pmatrix},\quad r = \sqrt{x^2 + y^2 + z^2}$$

Per-axis Hall voltage $V_i = k_\text{hall} B_i$. Optional white field noise in tesla.

### Inverse
Assumes axial-only contact. Uses on-axis simplification $B_z = (\mu_0 m/4\pi)\cdot 2/z^3$:

$$z = \!\left(\tfrac{2\mu_0 m / 4\pi}{B_z}\right)^{1/3},\quad F = k_\text{elast}(z - z_0)$$

Clamped to 0 if reading falls below the rest baseline.

### Fallback
Missing `contact_xy` → collapses to $V_z$ only with a debug log (never silent).

---

## 9. Cross-Cutting Machinery

- **Sign inference** (`sensing/sign_inference.py`): hierarchical — global → modality (tactile/torque/tendon) → per-sensor override via XML custom numerics. Gripper-level sign read from `gripper_force_sign`/`force_control_sign`/`force_sign`, falling back to a distal-Z heuristic.
- **Tip-material profiles** (`TIP_MATERIAL_PROFILE_PARAMS` in `sensing/constants.py`): couple sensor family to MuJoCo XML contact parameters (Young, damping, Poisson, friction, conaffinity), ensuring simulated mechanics match the modelled physics.
- **Context manifolds** (`simulator/contact_analysis.collect_fingertip_samples`): clusters multi-side contacts (≤ 0.4 × tip_radius) so antagonist contacts emit *two* manifolds rather than averaging to ~zero. Penetration depth uses normal-projected penetration:

  $$d = \max(0,\,-\text{contact.dist})\cdot |\hat n_\text{contact}\cdot \hat n_\text{tip}|$$

- **No-contact gate:** distance > 3 cm → no contact, regardless of model.

---

## 10. Soft-Contact Modelling — How and Where

A subtle but important question: where does the actual *softness* of the fingertip live? The answer is **two distinct layers, with non-overlapping responsibilities**.

### Layer 1: MuJoCo physics (mechanics — ground truth)
Selectable per scene via `tip_body_type`:

- **`basic_soft`** (default): rigid geom pairs with the **compliant contact solver**. Compliance comes from `solref` and `solimp` parameters (reference time-constant and impedance: $a, b, c, d$). Geom-level Young/damping/Poisson values are mapped to `solref`/`solimp` strings by `solref_solimp_from_material()` in `sensing/calibration.py:165` (calibration curves at lines 256-289), then injected by `tip_xml_library.py:237-239`.
- **`flexcomp`**: MuJoCo's deformable body. Compliance set directly via the `<elasticity young="..." poisson="..." damping="..."/>` block in the XML (`tip_xml_library.py:62-64`).

The XML template chosen at `tip_xml_library.py:596` decides which backend renders.

`TIP_MATERIAL_PROFILE_PARAMS` is the **single source of truth** for the material parameters used by *both* backends (`sensing/constants.py:108-174`). Default profile per family: P1 → `passive_structural`, N1 → `force_tracking`, A2 → `soft_biomimetic`.

### Layer 2: Python sensor-side post-processing (transduction)
`contact_analysis.collect_fingertip_samples()` (`simulator/contact_analysis.py:389-540`) reads MuJoCo's `contact[]` and `mj_contactForce()` results and produces a `FingertipContactSample` context dict. **It never modifies contact state — it is read-only.** Each sensor model then layers its own dynamics on top of that context.

| Layer | What it represents | Where it lives |
|-------|---------------------|----------------|
| MuJoCo `solref`/`solimp` or flexcomp `<elasticity>` | Bulk elastomer mechanics — how much the fingertip yields under load, contact normal force, penetration | XML, solved by MuJoCo |
| `contact_analysis` | Read MuJoCo state, cluster manifolds, compute normal-projected depth | Python, read-only |
| P1 `_compliance_alpha`, hysteresis, soft-tanh | Sensor-side viscoelastic damping, loading/unloading loop, electrode saturation | `passive_p1.py` |
| N1 `depth_dynamics_tau_s` | Membrane/air-pocket transduction lag from depth to ADC voltage | `pneumatic_n1.py` |
| D1 RC high-pass | Charge-bleed dynamics of piezo + amplifier input impedance | `piezoelectric_d1.py` |
| H1 `k_elast`, `lateral_k` | Magnet displacement vs force (couples mechanics to field model) | `hall_h1.py` |

---

## 11. Critical Assessment — Does Sensor-Side Compliance Make Sense?

> *"MuJoCo already simulates a soft tip. Are the Python-side compliance/hysteresis filters duplicating math, or do they earn their keep?"*

### The honest tension
MuJoCo's soft-contact solver (or flexcomp) does already model:

1. Bulk fingertip deformation and contact normal force.
2. Mild damping via `solref` / `solimp` / `<elasticity damping>`.
3. Friction-induced shear via the contact cone.

So the *mechanical* compliance question — "how much does the tip squish, and what normal force does that produce?" — is genuinely answered by MuJoCo. Re-implementing **bulk compliance** in Python would be redundant and would risk inconsistency.

### Why the sensor-side filters still earn their keep
The Python-side dynamics model **transduction**, not mechanics — and these are physically distinct phenomena:

1. **Hysteresis (P1, R1):** MuJoCo's contact solver is conservative on the no-friction path. It does not model the *electromechanical* loop area of an elastomer-electrode interface, which dissipates energy through rate-dependent polymer relaxation, electrode-skin interfacial slip, and (in conductive composites) percolation reorganisation. These are sub-bulk, electrode-local effects that physics-level FEM would catch but `solref`/`solimp` will not.
2. **High-pass dynamics (D1):** The piezoelectric output **must** behave like $\dot F$, not $F$. There is no MuJoCo knob that produces this — it's an electrical RC effect on top of mechanics, fundamentally not a contact phenomenon.
3. **Membrane/air-pocket lag (N1 `depth_dynamics_tau_s`):** A real pneumatic transducer has a finite-volume air cavity with its own time-constant that is decoupled from the elastomer Young's modulus. MuJoCo's contact stiffness controls how fast the *tip* settles; it cannot control how fast the *air pressure* reaches equilibrium inside the chamber.
4. **Forward signal nonlinearity (N1 quadratic, R1 power-law, H1 dipole):** These are voltage/resistance/field maps, not mechanics. MuJoCo has no concept of an ADC.
5. **Multi-channel aggregation rules (N1):** A real distributed taxel array exhibits artefacts (outlier spikes, asymmetric contact bias) that the controller must reject. This is signal processing, not physics.

### When the answer is "yes, it is redundant"
There is one place where the layers genuinely overlap and the criticism is fair: **P1's compliance low-pass filter**. The first-order filter

$$F_\text{sensed} = \alpha F_\text{applied} + (1-\alpha)F_\text{prev}$$

with $\alpha$ derived from Young's modulus is *partly* a duplication of what MuJoCo's `solref` already does. The justification is that MuJoCo's compliant-contact solver is calibrated for *contact stability*, not for matching a specific elastomer's measured force-vs-time response curve. The Python filter gives a cheap, easily-tuned knob to fit experimental data without re-running calibration of `solref`/`solimp`. This is a pragmatic, not principled, reason — and it does carry a real cost: two compliance models in series can mask each other during identification.

### Verdict
- **D1 high-pass, R1 power-law, N1 quadratic + air-cavity lag, H1 dipole, A2 MLP, N1 aggregation rules** → all model genuinely separate physics from MuJoCo's contact solver. Keep them.
- **P1 compliance + hysteresis** → defensible as transduction (electrode-skin loop is real), but the bulk-compliance component overlaps with `solref`/`solimp`. Worth a calibration audit: if `tip_material_profile=passive_structural` already produces the right macroscopic time-constant in MuJoCo, the P1 filter should be re-tuned to model only the *residual* electromechanical lag rather than the full elastomer response. Otherwise, parameter identification will be ambiguous.
- **MuJoCo-side compliance** (`solref`/`solimp`, flexcomp `<elasticity>`) is not optional — it is the only place that produces the correct **contact normal force** and **penetration depth** that every sensor model then consumes via context.

In short: **MuJoCo handles mechanics, Python handles transduction**, and the tip-material profile system is what keeps them consistent. The only place the boundary is fuzzy is P1, and that is a known calibration risk rather than a structural redundancy.

---

## 12. Reading the Code in Order

To trace one full step end-to-end:

1. `simulator/contact_analysis.py` — builds `context` dict (depth, surface_xy, manifolds).
2. `models/<family>.py::read()` — forward physics → raw signal.
3. `models/<family>.py::infer_force()` — inverse → force estimate per channel.
4. `pneumatic_n1.py::aggregate_channel_forces` (or family-equivalent) — multi-channel collapse.
5. Filter stage — contact hysteresis, EMA, deadband → controller-facing $F_\text{filt}$.
6. `robotics/control/` consumes $F_\text{filt}$ in PID/MPC.

For deeper math, the frozen reference is [N1 Equation Sheet](n1-equation-sheet.md). For adding a new family, see [Adding Sensor Families](../guides/adding-sensor-families.md).

## See Also

> [Sensor Modeling](../design/sensor-modeling.md) — short reference and pipeline overview
> [N1 Equation Sheet](n1-equation-sheet.md) — frozen mathematical contract
> [Adding Sensor Families](../guides/adding-sensor-families.md) — implementation walkthrough
> [Force-Response Validation](../guides/force-response-validation.md) — comparing simulated to experimental data

# Sensor Modelling Roadmap

**Navigation:** [Platform Guide](./01-platform-guide.md) · [Paper Summary (Hardman et al., 2025)](./04-paper-summary-hardman-2025.md) · [Roadmap and Collaboration](./06-roadmap-and-collaboration.md)

Goal: keep sensor modelling scientifically grounded in the paper while remaining deployable in the current MuJoCo runtime and UI stack.

## 1) Current Implementation Snapshot (As Of 2026-03-12)

The current codebase is in a phase-1 implementation state and already ships the full routing path for three model families.

- Implemented families: P1 (passive), N1 (analytical pneumatic), A2 (surrogate).
- Runtime sensor factory is strict by family and intentionally falls back unknown models to ideal for stability.
- Legacy compatibility flags have been removed from normalized config.
- Tip injection is now driven by an editable XML library with per-family explicit templates and parameter overrides.
- XML tip injection currently supports tip families: IDEAL, P1, N1, A2.
- Tip backend selection is now modular per tactile channel: `flexcomp` (true deformable) or `basic_soft` (lightweight soft geom approximation).
- Soft-touch context for N1 is partially physics-aware via contact depth and fallback depth from force/stiffness.
- A2 supports optional surrogate artifact loading (NPZ weights), with deterministic fallback if no artifact is found.

This means the infrastructure is no longer conceptual: it is implemented, tested, and usable for P1/N1/A2.

## 2) Paper Alignment Status By Sensor Group

Common benchmark geometry from paper remains the target baseline:

- Cylinder diameter: 25 mm.
- Tip cap radius: 12.5 mm.

Sensor family status against paper scope:

- Group 1 (data-rich EIT): A2 and G1.
  - A2: partially implemented (surrogate plumbing in place, paper-calibrated artifact/training still pending).
  - G1: not implemented yet.
- Group 2 (sim2sim EIT twins): A1, F1, F2, R1.
  - Not implemented yet.
- Group 3 (analytical low-dimensional): N1, B1, Z1, H1.
  - N1: implemented in analytical form.
  - B1, Z1, H1: not implemented yet.
- Group 4 (passive mechanics): P1, P2, T1, T2.
  - P1: implemented as passive family.
  - P2, T1, T2: not implemented yet.
- Q1 (capacitive): still excluded from prioritized modelling due to reliability limitations noted in paper.

## 3) Updated Architecture For This Repository

The practical architecture should stay hybrid, but now with explicit implementation boundaries.

### 3.1 Runtime Layer (already in place)

- Sensor processor routing via family-specific processors.
- Contact-derived runtime context (contact xy, force, compression depth).
- Per-sensor configuration normalized before processor construction.

### 3.2 Morphology/XML Layer (already in place)

- Explicit family templates for tip blocks in sensing tip XML library.
- Per-sensor parameter injection via tip_xml/xml params.
- Family-specific scalar model fields exposed into template formatting context.

### 3.3 Data/Calibration Layer (next major gap)

- Real calibration curves and datasets are not yet integrated into reproducible training/calibration artifacts.
- A2 currently needs paper-grounded surrogate training output to replace deterministic fallback behavior.

## 4) Family-Specific Modelling Plan (Re-based To Current Code)

### 4.1 P1 (Passive) - Harden and Calibrate

- Keep signal output empty or pass-through force proxy.
- Calibrate material/contact parameters against paper normal/inward/outward force-displacement curves.
- Promote tuned defaults into tip_xml parameters and profile-level presets.

Done: runtime family routing and editable XML injection.
Next: quantitative fit + validation plots.

### 4.2 N1 (Analytical Pneumatic) - Improve Physical Faithfulness

- Current model uses polynomial voltage-depth mapping with depth inferred from contact context.
- Add paper-driven calibration workflow from measured response curves.
- Add explicit bounds and hysteresis option after first fit pass.

Done: analytical processor and context-based depth fallback are integrated.
Next: coefficient identification from benchmark data and directional validation.

### 4.3 A2 (Surrogate) - Replace Fallback With Trained Artifact

- Keep existing surrogate interface and artifact loading contract.
- Train and export an A2 artifact from paper supplementary dataset (PCA + MLP).
- Validate error against contact localization targets reported in paper summary.

Done: runtime surrogate plumbing and artifact interface.
Next: training pipeline, artifact versioning, and benchmark acceptance thresholds.

### 4.4 Remaining Families - Staged Expansion

- Wave 1: G1, B1, Z1 (highest information gain with moderate complexity).
- Wave 2: H1, P2, T1, T2.
- Wave 3: A1, F1, F2, R1 (after sim2sim FEM data generation tooling exists).

## 5) Multimodal Overlays (Paper Figure 5) - Project Position

These are important but should be introduced after baseline mechanical/force fidelity is stable.

- Human-touch overlay for conductive AC families:
  - Add object tag `is_human`.
  - Inject calibrated AC channel offset/spike profile.
- Temperature overlay for selected families (for example B1/A1):
  - Add object temperature metadata.
  - Apply calibrated baseline shift model.

Priority: medium. Do not block phase-1 calibration closure.

## 6) Immediate Next Steps (Actionable)

### 6.1 Next 1-2 Weeks

1. Freeze phase-1 acceptance metrics for P1, N1, A2.
2. Define force-curve fit error thresholds (normal/inward/outward).
3. Define output stability thresholds under repeated seeds.
4. Build calibration scripts that ingest paper-derived curve points and output versioned coefficients.
5. Add a trained A2 artifact placeholder workflow (dataset schema + training script interface), even before final weights are available.
6. Add validation report templates in `data/plots/model_validation_reports` for P1/N1/A2.

### 6.2 Next 3-6 Weeks

1. Deliver first calibrated P1 and N1 configs and compare against paper curve trends.
2. Integrate first true A2 trained artifact and lock artifact loading/version conventions.
3. Implement G1 surrogate family using same artifact contract.
4. Add contact-site robustness checks to avoid false no-contact readings when sites are poorly placed.

### 6.3 Next 6-12 Weeks

1. Implement B1 and Z1 analytical tactel models.
2. Add P2/T1/T2 passive variants with anisotropic option for T2.
3. Finalize benchmark protocol package for reproducible sensor model comparison.

## 7) Quality Metrics and Reporting Pack

Every family update should ship a report pack with:

- calibration input dataset/version,
- fit coefficients or artifact hash/version,
- fixed-seed reproducibility runs,
- comparative plots against prior baseline,
- pass/fail against acceptance thresholds.

Recommended minimum metrics:

- curve-fit error for normal/inward/outward trajectories,
- run-to-run variance under fixed seeds,
- fallback activation rate (must be explicit and explainable),
- latency or throughput impact on runtime loop.

## 8) Definition Of Done For Sensor Modelling V1.5

The sensor modelling track is considered complete for V1.5 when:

- P1, N1, A2, and G1 are all runnable from presets and XML injection.
- At least one calibrated artifact/config exists per implemented family.
- Validation outputs are reproducible and stored with explicit metadata (dataset, fit settings, seed, date).
- Model fallbacks are explicit and documented (no silent behavior changes).

## 9) N1 Equation Sheet: Contact To UI Curves

This section is intentionally equation-first.

### 9.1 Symbols

- t: simulation time.
- i: tactile channel index (for example left tip, right tip).
- r_i(t): raw MuJoCo tactile scalar from sensordata.
- d_i(t): compression depth estimate.
- V_i(t): N1 modeled measurement (ADC-like output).
- F_i(t): inferred force from N1 inversion.
- s_i: runtime sign multiplier for channel i.
- k_i: stiffness_n_per_m for channel i.

### 9.2 Contact Context and Depth

- Nearest contact is associated to tactile site.
- If nearest contact distance > 0.03 m, channel context is no-contact.
- Depth from penetration when available:

  d_i(t) = max(0, penetration_depth_i(t))

- N1 fallback depth when penetration is missing:

  d_i(t) = max(F_n_i(t), r_i(t)) / k_i

### 9.3 N1 Forward Model (ADC Plot Source)

For each tactile channel:

  V_i(t) = c0_i + c1_i * d_i(t) + c2_i * d_i(t)^2

with optional clamp:

  V_i(t) = clip(V_i(t), Vmin_i, Vmax_i)

UI ADC channel traces are V_i(t).

### 9.4 N1 Inverse Model (Force Path)

Depth estimate from measured V_i(t):

- If |c2_i| near 0:

  d_hat_i(t) = (V_i(t) - c0_i) / c1_i

- Else solve:

  c2_i * d^2 + c1_i * d + (c0_i - V_i(t)) = 0

Choose the smallest non-negative real root.

Then force estimate:

  F_i(t) = max(0, k_i * d_hat_i(t))

Apply deadzone:

  F_i(t) = 0 if F_i(t) <= deadzone_i

Apply sign:

  F_i_signed(t) = s_i * F_i(t)

### 9.5 Multi-Channel Aggregate and Filter

Raw aggregate over active tactile channels S(t):

- |S| = 1:

  F_raw_agg(t) = F_1_signed(t)

- |S| = 2:

  F_avg = mean(F_i_signed), F_max = max(F_i_signed), F_min = min(F_i_signed)

  blend = clip(|F_max - F_min| / 1.2, 0, 1)

  F_raw_agg(t) = blend * F_max + (1 - blend) * F_avg

- |S| >= 3:

  F_raw_agg(t) = 0.65 * percentile25(F_i_signed) + 0.35 * mean(F_i_signed)

Peak channel force:

  F_raw_peak(t) = max_i |F_i_signed(t)|

Filtered smart force (controller-facing):

- Contact hysteresis from peak force:
  - enter if F_raw_peak > 0.08
  - exit if F_raw_peak < 0.04
- alpha = 0.35 in contact, alpha = 0.12 out of contact

  F_filt(t) = alpha * F_raw_agg(t) + (1 - alpha) * F_filt(t - dt)

Deadband outside contact:

  F_filt(t) = 0 if |F_filt(t)| < 0.015 and not in contact

### 9.6 Exact Mapping to UI Curves

- Force Filtered curve:

  y_force_filtered(t) = F_filt(t)

- Force Raw Aggregate curve:

  y_force_raw_aggregate(t) = F_raw_agg(t)

- Force Raw Peak curve:

  y_force_raw_peak(t) = F_raw_peak(t)

- Force Ideal curve:

  y_force_ideal(t) = aggregate_i(s_i * r_i(t))

using the same channel aggregation rule as for F_raw_agg.

- Per-channel ADC curves:

  y_adc_i(t) = V_i(t)

### 9.7 Mechanical vs Sensoring Roles

- Flexcomp tip structure provides deformation mechanics and contact response.
- Touch site is the sensing anchor for MuJoCo touch sampling and nearest-contact context.
- N1 model consumes depth/context to produce V_i(t), then inversion recovers F_i(t) for control and force plotting.
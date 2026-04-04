---
type: prompt
status: archived
updated: 2026-04-04
version: 1.0
tags: [prompt, sensors, controller, overhaul, planning]
name: "Plan Sensor And Controller Overhaul"
description: "Paper-grade planning prompt for a deep sensor and controller overhaul with morphology-agnostic control and multimodal sensor realism."
argument-hint: "Scope boundaries, fidelity targets, and implementation order constraints."
agent: "OPT Development Generalist"
campaign: "sensor-controller-overhaul"
phase: "plan"
---

This historical planning prompt is retained for context and has been superseded by:

- `.github/prompts/sensor-realism/plan.prompt.md`
- `.github/prompts/sensor-realism/implement.prompt.md`
- `.github/prompts/control-runtime-safety/triage.prompt.md`
- `.github/prompts/control-runtime-safety/implement.prompt.md`

# Plan: Sensor & Controller Overhaul for Paper-Grade Sim2Real

## TL;DR
Overhaul the sensor modeling pipeline to faithfully simulate the 15 fingertip types from Hardman et al. (2025) with orientation-dependent responses, electronic circuit emulation, and MuJoCo soft-contact deformation. Rewamp the control system to be morphology-agnostic (any N-DOF gripper) with unified position+force control, joint encoder modeling, and auto-tuning infrastructure. Update UI/plots for the new subsystems.

## Selected Sensor Subset (7 of 15 - maximizes diversity, minimizes redundancy)
- N1 - DC pneumatic, 1-ch, linear response, simplest baseline
- B1 - DC piezoresistive (velostat), 2-ch, strong temperature response
- H1 - DC Hall effect (3-axis chip + magnets), 3-ch, directional
- Z1 - DC FSR, 2-ch, rigid quantitative force reference
- G1 - AC hydrogel EIT, 1680-ch, best localization (0.88mm), biodegradable
- A1 - AC organogel EIT, adhesive, large hysteresis, ionic piezoresistive
- F2 - AC conductive TPU, thin shell, strong human-touch response

---

## Phase 1 - Sensor Architecture Overhaul (Foundation)

### Step 1.1: Multi-Orientation Force Response Model
*Files:* `src/robot_grasp/sensing/models.py`, new `src/robot_grasp/sensing/orientation.py`

- Add `ForceOrientation` enum: `NORMAL`, `INWARD`, `OUTWARD`, `SHEAR_X`, `SHEAR_Y`
- Create `OrientedTransferModel` class that holds separate transfer functions per orientation (from separate .mat files: `_normal.mat`, `_bent.mat`, `_straight.mat`)
- Interpolate between orientation-specific responses based on contact angle from MuJoCo contact frame
- Reference: Paper Fig 3b - all 15 sensors tested in 3 poses, markedly different force-displacement curves per orientation
- `ModeledDataSensor` gains an `orientation_map: dict[ForceOrientation, TransferFunction]` replacing the single `transfer_function`

### Step 1.2: Mechanical Property Layer (Soft-Rigid Spectrum)
*Files:* `src/robot_grasp/sensing/models.py`, new `src/robot_grasp/sensing/mechanical.py`

- Extract `FingerDeformationModel` from `models.py` -> dedicated `mechanical.py` module
- Add `MaterialMechanicalProfile` dataclass with per-sensor material properties:
  - `shore_hardness`, `youngs_modulus_pa`, `poissons_ratio`, `viscosity_pa_s`
  - `anisotropy_axes` (for T1/T2-like gradient structures)
  - `adhesion_coefficient` (for A1/A2 sticky surfaces - paper section 3.2)
- Integrate with MuJoCo `solref`/`solimp` contact parameters: soft sensors get low `solimp[0]` (wider contact) and slower `solref` (spring-damper), rigid sensors get stiff contacts
- `build_active_xml()` in `simulation/xml_builder.py` modifies contact parameters based on active fingertip material profile

### Step 1.3: Electronic Circuit Model Expansion
*Files:* `src/robot_grasp/sensing/models.py` (ElectricalPhysicsSensor), new `src/robot_grasp/sensing/circuits.py`

- Extract circuit models from `ElectricalPhysicsSensor` methods into a `CircuitModel` protocol with implementations:
  - `PiezoresistiveBridgeCircuit` - for B1 (velostat voltage divider, R_ref=1.5kOhm) and Z1 (FSR with R_ref=4.6kOhm)
  - `CapacitiveACCircuit` - exists, refine for Q1 capacitive sensor (5-layer BCC lattice)
  - `PiezoelectricChargeCircuit` - exists, low priority
  - `PneumaticPressureCircuit` - NEW for N1: models MPXH6115AC6U pressure sensor transfer (V_out = V_s x (0.009xP - 0.095)) where P is hemispherical chamber pressure from deformation
  - `HallEffectCircuit` - NEW for H1: TMAG5273 3-axis hall chip, models magnetic field from 3 embedded NdFeB magnets displaced by silicone deformation. B-field from each magnet as dipole: B(r) proportional to 1/r^3. Silicone deformation maps force to magnet displacement via deformation model.
  - `EITMultiplexedCircuit` - NEW for G1/A1/F2: models 8-electrode tetrapolar excitation at 10kHz, conductivity changes from strain (ionic species mobility for A1, piezoresistive for G1), 1680 electrode combinations per frame. Simplified as: dominant N channels ranked by PCA, modulated by strain/temperature/touch.
- Each circuit takes `(site_forces, deformation_state, context)` -> raw_voltage/adc_value
- Reference existing `_piezoresistive_bridge_adc`, `_capacitive_ac_adc`, `_piezoelectric_adc` as starting points

### Step 1.4: Sensor Catalog Registry
*Files:* new `src/robot_grasp/sensing/catalog.py`, update `presets.py`

- Create `SensorCatalog` - central registry mapping sensor IDs to complete specs:
  - `SensorSpec(id, family, sensing_type: DC|AC|Passive, circuit_model, material_profile, geometry, orientation_responses, noise_profile, multimodal_responses: {temperature, human_touch})`
- Migrate `_FAMILY_PRESETS` and `_ELECTRICAL_PRESETS` into catalog entries
- Catalog is the single source of truth for creating any sensor processor
- Each sensor has a `characterization_summary` dict with paper Table 1 benchmarking metadata (time, axes tested)

### Step 1.5: Temperature & Human-Touch Multimodal Channels
*Files:* `src/robot_grasp/sensing/models.py`, update context pipeline in `simulation/envs/pinch_task.py`

- Current: `ACSensorPhysicsParams` has `temperature_gain` and `human_touch_gain` - good foundation
- Enrich with per-sensor temperature correlation from paper Fig 5c:
  - B1: very high temperature correlation (material property of velostat)
  - A1: visible response over hundreds of channels
  - Others: minimal
- Human touch model (Fig 5a): AC sensors (G1, A1, F2) show 2-9x response magnification on human contact vs insulated touch. DC sensors (N1, Z1, B1, H1) show negligible difference. R1 (insulated outer layer) blocks human touch.
- `SensorContext` dataclass replaces ad-hoc `context` dict: typed fields for `temperature_c`, `human_touch: bool`, `contact_location_xy`, `contact_normal`, `benchmark_mode`

---

## Phase 2 - MuJoCo Soft Contact Integration

### Step 2.1: Per-Fingertip Contact Parameterization
*Files:* `src/robot_grasp/simulation/xml_builder.py`, sensor_geometry XMLs

- Extend `build_active_xml()` to inject per-fingertip `solref`/`solimp` into contact `<pair>` or `<default>` elements based on `MaterialMechanicalProfile`:
  - Soft (A1, A2, P2): `solref="0.02 1"`, `solimp="0.9 0.95 0.001"` -> wide, compliant contact
  - Medium (G1, N1): `solref="0.01 1"`, `solimp="0.7 0.9 0.001"` -> moderate compliance
  - Rigid (F1, Z1, B1): `solref="0.004 1"`, `solimp="0.3 0.8 0.001"` -> stiff, narrow contact
- This makes the physical grasping dynamics differ between soft and rigid sensors - critical for realistic force profiles

### Step 2.2: Contact Frame Extraction for Orientation
*Files:* `src/robot_grasp/simulation/envs/pinch_task.py`

- `_build_contact_context()` already extracts contact location and force - extend to also extract:
  - Contact frame normal vector relative to fingertip frame -> determine `ForceOrientation`
  - Tangential force decomposition -> shear components for Hall effect / EIT
  - Contact patch area (from MuJoCo `solref` integration) -> correlates with compliance
- Feed orientation into sensor `read()` call so the correct orientation-specific transfer function is used

---

## Phase 3 - Position Sensor Modeling

### Step 3.1: Joint Encoder Model
*Files:* new `src/robot_grasp/sensing/encoders.py`

- `EncoderModel` class: models a rotary encoder on each joint
  - Parameters: `resolution_bits` (e.g., 12-bit -> 4096 counts/rev), `noise_std_rad`, `drift_rate_rad_per_s`, `quantization_step_rad`, `latency_s`
  - `read(true_joint_angle, dt)` -> quantized + noisy angle measurement
- `PotentiometerModel` class: analog position sensor
  - Parameters: `linearity_error_pct`, `noise_std_v`, `voltage_range`, `dead_zone_deg`, `temperature_drift_v_per_c`
  - `read(true_joint_angle, dt, temperature_c)` -> noisy voltage proportional to angle
- `ResolverModel` class: high-accuracy but with RDC conversion artifacts
  - Parameters: `accuracy_arcmin`, `rdc_bandwidth_hz`, `tracking_rate_rpm_max`, `noise_floor_lsb`
  - `read(true_joint_angle, angular_velocity, dt)` -> high-precision angle with dynamic tracking error

### Step 3.2: Integration into Observation Pipeline
*Files:* `src/robot_grasp/simulation/envs/pinch_task.py`, `PhysicsThreadSensorMixin`

- Each joint actuator can have an associated position sensor model
- `_get_observations()` returns both ideal and modeled joint positions
- Controllers receive modeled positions (not ideal) when position sensors are enabled
- Configuration: per-joint encoder type and parameters in sensor config

---

## Phase 4 - Control System Overhaul

### Step 4.1: Kinematic Abstraction Layer
*Files:* new `src/robot_grasp/control/kinematics/gripper_kin.py`, update `topology.py`

- `GripperKinematics` protocol:
  - `forward(joint_angles) -> fingertip_poses` (per-finger Cartesian position)
  - `jacobian(joint_angles) -> J` (maps joint velocities to fingertip velocities)
  - `dof` property, `finger_count` property
  - `joint_limits` property
- Implementations:
  - `PinchGripperKinematics` - 2-finger, 1-2 DOF per finger (existing pincer, robotiq)
  - `MultiFingerGripperKinematics` - N-finger, M-DOF per finger (3/4 finger grippers)
- Inferred from XML topology + joint hierarchy
- Replaces ad-hoc prox/dist weight splitting with proper kinematic distribution

### Step 4.2: Unified Position-Force Controller
*Files:* new `src/robot_grasp/control/feedback/hybrid.py`, update `pid.py`, `mpc.py`

- `HybridController` - outer loop orchestrator:
  - Position mode: joint-space PD control with encoder feedback -> approach/retract/reposition
  - Force mode: existing PID or MPC with force sensor feedback -> grasp/slip prevention
  - Transition logic: position->force on contact detection, force->position on release
  - Per-finger independence: each finger can be in different mode (e.g., finger 1 holds force, finger 2 repositions)
- Existing PID and MPC become inner-loop components within HybridController
- `PositionController` class: joint-space PD with gravity compensation
  - `kp_joint`, `kd_joint` per joint
  - Reads from encoder models (modeled angles)
  - Outputs joint torque/velocity commands
- Force controller (PID/MPC) reads from force sensor models (modeled forces)

### Step 4.3: Morphology-Agnostic Control Distribution
*Files:* update `src/robot_grasp/control/inference/topology.py`, update physics thread

- Extend topology inference to also infer `GripperKinematics`
- `_apply_gripper_topology_control()` uses Jacobian-based force distribution instead of static prox/dist weights
- For N-finger grippers: grasp wrench optimization - distribute target force across fingers to maintain grasp stability
- Current bilateral/multi-actuator/single-actuator topology stays as detection, but control distribution uses kinematics

### Step 4.4: Auto-Tuning Infrastructure
*Files:* new `src/robot_grasp/control/tuning/auto_tune.py`, update `optimization/interfaces.py`

- `ControllerAutoTuner` class:
  - Runs N simulation episodes with different controller parameters
  - Evaluates using `ObjectiveScore` (from `evaluation/objectives.py`)
  - Uses ideal sensor values as ground truth for fitness evaluation
  - Uses modeled sensor values as controller inputs (teacher-student paradigm)
- Tunable parameters:
  - PID: kp, ki, kd, contact thresholds, velocity limits
  - MPC: Q, R, horizon, observer gains (L_f, L_d), stiffness model (k0, k1)
  - Hybrid: transition thresholds, per-finger gains
- Connects to `Optimizer` protocol for pluggable search backends
- Seeds `ExperimentRegistry` with tuning results

---

## Phase 5 - UI & Plotting Updates

### Step 5.1: Sensor Catalog Browser
*Files:* `src/robot_grasp/ui/dashboard/interaction/controls.py`

- Replace flat sensor model dropdown with catalog-aware browser:
  - Group by sensing family (DC/AC/Passive)
  - Show characterization summary (sensitivity range, modalities, orientation responses)
  - Per-sensor toggles for: deformation, noise, temperature response, human touch
  - Preview of transfer curves (small inline sparkline)

### Step 5.2: Multi-Sensor & Multi-Orientation Plots
*Files:* `src/robot_grasp/ui/dashboard/analysis/plotting.py`, `src/robot_grasp/ui/dashboard/interaction/runtime.py`

- New plot panel: Sensor Characterization - shows force -> ADC curve for active sensor in real-time with ground truth overlay
- Orientation indicator on force plot: shows whether current contact is normal/inward/outward
- Position sensor plot: shows ideal vs. modeled joint angles for each joint
- Multi-finger force distribution plot: per-finger force contribution

### Step 5.3: Controller Mode Visualization
*Files:* `src/robot_grasp/ui/dashboard/analysis/plotting.py`

- Hybrid controller state visualization: per-finger mode indicator (Position/Force/Idle)
- Phase timeline: color-coded regions showing PRECONTACT/TRACK/RELEASE per finger
- Kinematic visualization: fingertip poses in workspace view

### Step 5.4: Analysis Plots for New Models
*Files:* `src/robot_grasp/analysis/plotting/sensor_validation.py`

- Multi-orientation comparison plot: overlays normal/inward/outward for same sensor
- Circuit model validation plot: raw ADC vs expected from circuit equations
- Position sensor validation: encoder/pot/resolver noise comparison
- Temperature/human touch response plots for multimodal analysis

---

## Phase 6 - Tests & Validation

### Step 6.1: New Unit Tests
- `test_orientation_transfer.py` - orientation-dependent response switching
- `test_circuit_models.py` - each circuit model (pneumatic, Hall, EIT) against known values
- `test_encoders.py` - encoder quantization, pot linearity, resolver tracking
- `test_hybrid_controller.py` - position-force transitions, multi-finger independence
- `test_gripper_kinematics.py` - forward kinematics, Jacobian correctness
- `test_soft_contact_params.py` - MuJoCo contact parameter injection
- `test_sensor_catalog.py` - catalog registry, spec completeness

### Step 6.2: Integration Validation
- Run the active model-validation pipeline with new orientation-aware models
- Run existing scenarios with hybrid controller
- Verify backward-compatible degradation: `IdealSensor` still works unchanged

---

## Relevant Files

### Modify
- `src/robot_grasp/sensing/models.py` - Add orientation map, extract deformation model, expand `SensorContext`
- `src/robot_grasp/sensing/factory.py` - Wire new catalog-based sensor creation
- `src/robot_grasp/sensing/presets.py` - Migrate to catalog entries, add per-orientation .mat references
- `src/robot_grasp/sensing/geometry.py` - Extend for contact frame extraction
- `src/robot_grasp/simulation/xml_builder.py` - Inject soft contact params from material profiles
- `src/robot_grasp/simulation/envs/pinch_task.py` - Contact orientation extraction, position sensor pipeline
- `src/robot_grasp/control/feedback/pid.py` - Refactor as HybridController inner loop
- `src/robot_grasp/control/feedback/mpc.py` - Refactor as HybridController inner loop
- `src/robot_grasp/control/inference/topology.py` - Extend with kinematics inference
- `src/robot_grasp/ui/dashboard/interaction/controls.py` - Sensor catalog browser
- `src/robot_grasp/ui/dashboard/analysis/plotting.py` - New plot panels
- `src/robot_grasp/ui/dashboard/interaction/runtime.py` - New telemetry channels
- `src/robot_grasp/ui/runtime/shared/state.py` - New state fields for hybrid control, position sensors
- `src/robot_grasp/ui/runtime/shared/defaults.py` - Defaults for new parameters
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` - Position sensor observation
- `src/robot_grasp/ui/runtime/physics/thread.py` - Hybrid controller init, kinematic dispatch
- `src/robot_grasp/evaluation/objectives.py` - Add sensing_utility objective term
- `src/robot_grasp/robots/profiles.py` - Kinematics hints per profile

### Create
- `src/robot_grasp/sensing/orientation.py` - ForceOrientation, OrientedTransferModel
- `src/robot_grasp/sensing/mechanical.py` - MaterialMechanicalProfile, extracted FingerDeformationModel
- `src/robot_grasp/sensing/circuits.py` - CircuitModel protocol + 6 implementations
- `src/robot_grasp/sensing/catalog.py` - SensorCatalog, SensorSpec
- `src/robot_grasp/sensing/encoders.py` - EncoderModel, PotentiometerModel, ResolverModel
- `src/robot_grasp/control/kinematics/gripper_kin.py` - GripperKinematics protocol + implementations
- `src/robot_grasp/control/feedback/hybrid.py` - HybridController, PositionController
- `src/robot_grasp/control/tuning/auto_tune.py` - ControllerAutoTuner
- Tests: 7 new test files (see Phase 6)

---

## Verification

1. Sensor fidelity: Run orientation-aware model validation for each of 7 selected sensors (normal/inward/outward) and compare against paper Fig 3b/4a trends
2. Circuit model accuracy: Unit test each circuit against analytical expectations (e.g., pneumatic: V_out vs chamber pressure; Hall: B-field vs magnet distance)
3. Soft contacts: Load soft (A1) vs rigid (Z1) sensor -> verify visually different deformation behavior in MuJoCo viewer
4. Position sensors: Compare ideal vs modeled joint angles -> verify quantization/noise/drift characteristics
5. Hybrid controller: Run lift_cycle scenario -> verify smooth position->force->position transitions
6. Multi-morphology: Load pincer (2-finger) vs 3-finger vs 4-finger -> verify controller adapts without code changes
7. Auto-tuning: Run 10-step auto-tune on manual_hold -> verify objective score improves
8. UI completeness: All new plots render, catalog browser lists all 7 sensors with metadata
9. Regression: All existing tests pass (`pytest src/tests/`)
10. Temperature/touch: Set temperature context -> B1 shows strong response; set human_touch -> F2 shows 5x+ magnification

---

## Decisions

- No backward compatibility: Breaking changes to sensor API, controller API, and config schema are acceptable per user request
- Sensor subset: 7 of 15 sensors selected for implementation (N1, B1, H1, Z1, G1, A1, F2) - others can be added later using the same catalog infrastructure
- EIT localization: Deferred to lightweight implementation - rank channels by PCA variance, expose top-N as separate observation channels, but no neural network localization in simulation (can be added as post-processing)
- Controller training: Dual-mode infrastructure - fitness evaluated with ideal values, controller operates on modeled values. Both pathways available.
- Position sensor scope: Full catalog (encoder, potentiometer, resolver) - user requested all three
- Deformation scope: Both MuJoCo soft contacts AND sensor-layer visco-hyperelastic model (user selected)

## Further Considerations

1. Phase ordering: Phases 1-2 (sensors) and Phases 3-4 (control) are largely independent and could be implemented in parallel. Phase 5 (UI) depends on both. Recommend: start with Phase 1 -> Phase 4 in parallel, then Phase 2 -> Phase 3 -> Phase 5 -> Phase 6.
2. Data files: The existing .mat files cover `_normal`, `_bent`, `_straight` conditions. These map to NORMAL, INWARD, OUTWARD orientations. No new data collection needed - just reorganize loading.
3. MuJoCo version: Soft contact parameterization via `solref`/`solimp` is available in MuJoCo >=2.3. Verify workspace MuJoCo version before Phase 2 implementation.

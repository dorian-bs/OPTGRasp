---
type: reference
status: frozen
updated: 2026-04-09
tags: [paper, hardman-2025, reference]
---

> **Nav:** [Home](../index.md) / [Reference](.)
>
> [Parameter Ranges](parameter-ranges.md) | [Troubleshooting](troubleshooting.md) | [N1 Equations](n1-equation-sheet.md) | **Hardman 2025**

# Paper Reference — Hardman et al. (2025)

<!-- GOVERNANCE: FROZEN REFERENCE DOCUMENT
     This file is the authoritative reference for the Hardman et al. 2025 paper.
     It must NOT be summarized, condensed, or have sections removed during
     documentation reworks. Content below is derived directly from the published
     paper and constitutes the project's ground-truth record.
     Any future edits must be ADDITIVE (new sections, corrections, annotations)
     — never reductive. If in doubt, do not touch this file. -->

**Automated Benchmarking of Variable-Property Soft Robotic Fingertips to Enable Task-Optimized Sensor Selection**

- **Authors:** David Hardman, Benhui Dai, Qinghua Guan, Antonia Georgopoulou, Fumiya Iida, Josie Hughes
- **Journal:** Advanced Science, Volume 13, Issue 15 (Special Issue: Sustainable Materials in Soft Robotics and Electronics), 13 March 2026
- **DOI:** [10.1002/advs.202509991](https://doi.org/10.1002/advs.202509991)
- **First published online:** 20 August 2025
- **Access:** Open Access
- **Funding:** Engineering and Physical Sciences Research Council, grant EP/W524633/1

---

## 1 Abstract

Tactile fingertips are a vital component of biological dexterity, conveying environmental information through sensory systems. Sensorized robotic fingertips are needed to unlock robotic dexterity, versatility, and diverse interactions — significant interdisciplinary challenges. Hundreds of materials, transducers, and geometries are being developed for soft robotic sensing, but very few ways exist to compare them: a lack of characterization of the interplay between sensor morphologies, form factors, sensing technologies, material softnesses, and viscosities means that the full solution space is rarely explored.

In this work, 15 identically-shaped robotic fingertips are benchmarked by a fully automated system, covering 8 different materials and 6 broadly-ranging sensing mechanisms. Diverse mechanical and sensory datasets are collected over a 30-minute runtime, designed around 5 task-optimized characterization axes. Key findings include sensitivities to forces below 0.1 N, ninefold increases in response to human touches, and 0.88 mm localization across a single-material soft 3D fingertip using electrical impedance tomography. Optimizable tasks are demonstrated via self-configuration of a two-finger robotic gripper, and how robotic manipulators can be optimized over task, environmental, and lifetime timescales is discussed.

---

## 2 Introduction and Motivation

### 2.1 The Problem

- In natural organisms, tactile sensing evolved to facilitate dexterity across broad tasks and environments.
- Fingertip stiffness variations directly affect manipulation and perception capabilities, changing over lifetimes.
- In primates, mechanoreceptor density varies across species.
- No recognized approach exists for testing, comparing, and selecting from the hundreds of available materials, transducers, and morphologies for robotic fingertips.
- The combination of dexterity and versatility for embodied agents remains an unresolved cross-disciplinary challenge.

### 2.2 Prior Work

- **Shimoga and Goldenberg (1996):** Manually characterized mechanical properties of 6 non-sensorized robotic fingertips; argued necessity of soft materials.
- Since then, numerous sensorized robotic fingertips developed with core technologies including resistive, magnetic, vision-based, and pneumatic.
- Each new fingertip uses a different form-factor and functional materials, making optimized selection impossible without task-specific physical testing.
- A sensor's mechanical properties affect its force-deformation profile and act as a filter for information physically received from the environment.
- Each sensory transducer also filters information: pneumatic chambers and magnetic monitoring may filter out capacitive effect of human touch; stability of capacitive sensors could filter out temperature changes.
- In multi-fingered grippers, the combination space of material/transducer/morphology explodes. Typical solution: identical tips on every finger rather than exploiting custom information filtering.

### 2.3 This Work's Contribution

- Standardized platform where fingertips containing completely different materials and sensing mechanisms can be automatically evaluated.
- 15 separate robotic fingertips fabricated with identical form factors, mixing sensing technologies and materials.
- Dataset for a bank of 15 options enabling fingertips to be individually selected for a specific task, environment, or lifetime.
- Automatic toolchange mechanism enabling self-configuration of every fingertip used.
- Direct comparison and contrast of different soft robotic materials and sensing technologies — previously a bottleneck for multimodal manipulation and dexterity.
- Initial dataset, automated test details, and CAD files provided in supplementary materials.

### 2.4 Adaptability Timescales

The self-configurable benchmarked fingertip set creates adaptability across three timescales:

1. **Task:** Fingertips automatically interchanged to selectively filter information.
2. **Environment:** Key mechanical and sensor characteristics continuously varied within changing surroundings.
3. **Lifetime:** Worn-down fingertips replaced and biodegraded without pausing system functionality.

### 2.5 Sustainability

- Three of 15 benchmarked fingertips fabricated from sustainable materials.
- **Biodegradable hydrogel composition:** gelatin, glycerol, water, citric acid, sodium chloride.
- **Organogel fingertips:** Based on deep eutectic solvent (DES) of glycerol and choline chloride — considered a green sustainable solvent; biodegradable, non-toxic, no hazardous nanoscale particles.
- The network of hydrogen bonds between glycerol and choline chloride stabilizes the gel and reinforces mechanical properties.
- Worn-down sensors can be automatically replaced, and worn fingertips recycled/reused or sustainably biodegraded.

---

## 3 Setup Overview

### 3.1 Fingertip Geometry

- **Cylindrical body:** 25 mm diameter, 20 mm height.
- **Hemispherical tip:** 12.5 mm radius.
- **Base:** Custom toolchange mechanism for connection to actuated robotic finger.
- All driving motors contained within the fingertip for scalability to multi-finger implementations.

### 3.2 Single-Finger Benchmarking Platform

- **Motors:** 3 internal N20 DC motors per finger:
  - 2 actuated joints (MCP + PIP) with bevel gears and mechanical end stops, 0–90 deg range.
  - 1 motor controls automated toolchange mechanism.
- **Electronics:** Arduino Uno, EIT board, L9110 motor driver modules — kept external for scalability.
- **Load cell:** 10 kg, connected via HX711 amplifier, monitored by Arduino.
- **Gantry:** Automated Cartesian frame from Creality CR20 Pro 3D printer components; G-code serial control for x/y/z positioning and heated probe temperature control.
- **Electrical connections:** 8 spring-loaded connectors (1.5 mm diameter) per fingertip, flat contacts on fingertip base.

### 3.3 Toolchange Mechanism

- **Magnetic coupling:** 6 neodymium magnets (5 x 2.5 x 2 mm) circularly spaced with alternating polarities.
- Rotation of N20 motor by +/-60 deg aligns magnets to attract or repel 3 similarly positioned magnets in fingertip base.
- Fingertips held in 15-slot rack laser-cut from 3 mm plywood, with 3 anti-rotation notches per slot.
- **Timing:** 22 seconds for complete mechanical + electrical connect/disconnect cycle.
- **Dual-finger config:** Two fingers bolted to gantry, MCP joints separated by 98.4 mm, no load cell.

---

## 4 Fingertip Catalog (All 15)

### 4.1 DC Sensors (4)

| ID | Type | Material | Sensing Mechanism | Channels | Details |
|----|------|----------|-------------------|----------|---------|
| **N1** | Pneumatic | Ecoflex 00-30 silicone | Hemispherical air chamber (20 mm dia, 2.5 mm below skin); MPXH6115AC6U pressure sensor sealed with Sil-Poxy | 1 | 3 electrical connections (power + monitor via Arduino). Clean, near-linear response to applied forces. Cannot distinguish force direction from single channel. |
| **B1** | Piezoresistive | Velostat fabric + conductive yarn | Cross-point piezoresistive: one ground yarn below resistor layer, two perpendicular sensing yarns above forming two touch points (tip + 90 deg offset). Nitrile rubber insulation/waterproofing. | 2 | Monitored via voltage divider (1.5 kOhm). Responds only at specific transducer locations. Strong temperature responsivity governed by velostat material properties. |
| **Z1** | FSR | Ecoflex 00-30 on rigid PLA shell | Two circular force-sensitive resistors on rigid PLA shell through 3 mm Ecoflex layer. First: normal to tip. Second: 45 deg offset. | 2 | Monitored via voltage divider (4.6 kOhm). Responds only at specific transducer locations. |
| **H1** | Hall Effect | Ecoflex 00-30 silicone | 3-axis Hall effect chip (TMAG5273) at base; 3 embedded neodymium magnets (5 x 2.5 x 2 mm) in silicone cast. | 3 | I2C interface with Arduino. Responds only to deformations that physically move internal magnets. Unaffected by applied outward forces. |

### 4.2 AC Sensors (7)

All AC sensors (except Q1) use hollow shells (2 mm wall thickness) of continuous conductive material with 8 internal copper tape electrodes. Tetrapolar AC measurements at 10 kHz via serially-interfacing EIT board. All 1680 possible electrode combinations monitored per 1.95-second dataframe (high redundancy for data-driven channel ranking and noise accounting).

| ID | Material | Shell Details | Notes |
|----|----------|---------------|-------|
| **G1** | Gelatin hydrogel | Weight composition 1:1.5:1.5:0.2:0.1 gelatin powder (240 bloom) : glycerol : water : citric acid monohydrate : table salt. Mixed, homogenized at 50 deg C, cast, solidified 24 h. | Biodegradable. Remains flexible/stretchable over months. Near-linear response to normal forces below 1 N and lateral below 0.4 N, then plateaus. Sub-mm localization (0.88 mm avg error). Can be melted down and recast for recycling. |
| **A1** | Organogel (0.3 wt% MBA) | Precursor: 25 wt% acrylamide monomer, N,N-methylene bisacrylamide, 1 wt% ammonium persulfate, 7.2 wt% glycerol, 6 wt% choline chloride. Crosslinked 70 deg C for 1 h. Cast in silicone mold. | Piezoresistive via ionic species mobility of choline chloride. Resistant to drying and freezing (down to -20 deg C). Adhesive properties (sticks to surfaces). Large force responses with marked hysteresis. Visible temperature response over hundreds of channels. |
| **A2** | Organogel (0.6 wt% MBA) | Same precursor as A1 but with 0.6 wt% MBA. | Same mechanism as A1. Most compliant (shallowest force-displacement gradient). Localization: 2.2 mm avg error with ~500 channels. Adhesive surface beneficial for grasping small objects. |
| **F1** | Conductive TPU (carbon black) | 3D printed Filaflex, Shore 92A, 2 mm wall. | Effectively rigid shell at 2 mm thickness. Little force response in tested range. Strong human touch response, weak insulated force response — ideal for interactive tasks. |
| **F2** | Conductive TPU (carbon black) | 3D printed Filaflex, Shore 92A, 0.5 mm wall. | Deformable at 0.5 mm thickness. Similar human-touch properties to F1. |
| **R1** | Dual-layer composite | Inner: flexible conductive thermoplastic elastomer (Shinbon, 30A Shore). Outer: Ecoflex 00-30 silicone (2 mm). Cast silicone shell turned inside out, inner surface coated, folded back. | Outer surface insulated — no human-touch response. Responds to 5 N normal force and 1 N outward force. Loose connection issue with inward forces. |
| **Q1** | Multilayer capacitive | 5 layers conformal BCC lattice + conductive fabric electrodes (positive + ground). | 1 channel (not multiplexed EIT). Signal meter at 100 Hz, 115200 baud. Noisy response from loose connections — not considered in remaining analyses. |

### 4.3 Passive Fingertips (4)

| ID | Material | Fabrication | Properties |
|----|----------|-------------|------------|
| **P1** | Ecoflex 00-30 silicone | Solid, cast in 3D printed mold. | Moderate compliance. |
| **P2** | Ecoflex 00-30 silicone | Completely hollow, 2 mm shell thickness, cast in mold with insert. | Very soft/compliant — suited to delicate manipulation. |
| **T1** | TPU 95A (Purefil) | 3D printed via Prusa MK3S FDM with IceSL-generated anisotropic structure. theta=(0,0,0), Infill=15%, phi=(0,0,0)/(0.25,0.25,0.25), Isotropy=(1,1,1) for z<15.2mm, (0,0,0) for z>=15.2mm. | Anisotropic internal structure. |
| **T2** | TPU 95A (Purefil) | 3D printed with different IceSL parameters. theta=(0,0,0), Infill=15%, phi=(0.25,0.25,0.25)/(0,0,0)/(0,0,0), Isotropy=(0,0,0) z<15.2mm, (1,1,1) 15.2<=z<25.4mm, (0,0,0) z>=25.4mm. | Anisotropic — gradient shift visible in force curve when upper compliant portion fully compressed. Resembles human fingertip mechanical structure (compliant pad over rigid bone). |

---

## 5 Characterization Axes and Benchmarking Protocol

### 5.1 Five Task-Optimized Selection Axes

1. **Mechanical properties** (soft <-> rigid): Force vs. displacement in 3 discrete orientations (normal, inward, outward).
2. **Force responsivity** (sensitivity <-> robustness): Signal vs. force in same 3 orientations.
3. **Human touch responsivity**: Response to 0.2 N applied force from human finger vs. insulated surface.
4. **Temperature responsivity**: Signal correlation with applied temperature fluctuations (24–38 deg C, 3 oscillation cycles over 20 min).
5. **Localization**: Position-dependent signal responses tested via random probing (1000 probes for training dataset).

### 5.2 Automated Benchmarking Procedure

Fully automated after each fingertip is loaded (Video S1):

1. **Normal press:** Fingertip pressed against printer bed with known linear deformation profile. Load cell + sensor readings recorded. Direction reversed when either:
   - Normal force exceeds **6 N**, or
   - Applied deformation exceeds **10 mm**.

2. **Inward press:** Finger joints rotated to mechanical limits, pressed against normal surface. Reversal criteria: **2 N / 10 mm**.

3. **Outward press:** Same joint rotation approach. Reversal criteria: **2 N / 15 mm**.

4. **Temperature test:** Fingertip normally pressed onto 6 mm heating element with ground truth thermistor (criteria: 2 N / 15 mm). Temperature oscillated over 20-minute period.

5. **Human touch test:** Operator's fingertip pad-upward on printer bed; fingertip lowered by 0.1 mm increments until load cell reads above 0.2 N. Compared against 0.2 N normal readings on printer bed from automated tests.

### 5.3 Benchmarking Time Budget

| Axis | Description | Time |
|------|-------------|------|
| 1 | Automated fingertip change (connect + disconnect) | 22 s |
| 2 | Mechanical characterization (3 orientations) | <= 7.5 min |
| 3 | Force responsivity (included in mechanical tests) | <= 7.5 min |
| 4 | Human touch responsivity at 0.2 N | <= 116 s |
| 5 | Temperature responsivity | 20.5 min |
| 6 | Localization 1000-probe dataset (gels only, not in total) | 185 min |
| **TOTAL** | **(excluding localization)** | **<= 30.3 min** |

### 5.4 Channel Ranking Method

For multiplexed AC sensors, the 1680 channels were ranked by response using MATLAB's PCA function over each case's time series, then ranking by absolute magnitude of the 1680 principal components.

---

## 6 Results

### 6.1 Mechanical Properties

- The soft <-> rigid spectrum is clear under normal force: steepest gradient (F1, F2, B1) = little deformation, capable of transmitting high forces. Shallow responses (A2, P2) = suited to delicate manipulation.
- **T2 anisotropy:** Clear gradient shift once uppermost compliant portion fully compressed, resembling human fingertip (compliant pad + rigid bone).
- **Inward loading:** Softest fingertips (A1, A2, P2) form one end; more rigid sensors converge toward compliant response governed by finger's own mechanical stiffness (the upper stiffness limit of the compliant gripper).
- **Outward loading:** All but softest fingertips governed by finger stiffness — morphologically inbuilt compliance.
- Multidimensional properties available for selection: anisotropies and hysteresis, not just a single stiffness scalar.

### 6.2 Force Responsivity

- **Sensorized fingertip axes:** unimodal <-> multimodal, sensitivity <-> robustness, location independent <-> dependent.
- **N1:** 1 channel — highly responsive but cannot differentiate locations/stimuli.
- **H1:** 3 channels — some directional information extractable.
- **G1:** 1680 channels per frame — rich location/stimulus information, highly redundant and coupled.
- **G1 detail:** Clean, near-linear to normal forces below 1 N and lateral below 0.4 N, then plateau. Different channels plateau at different deformations — embodied large-deformation monitoring.
- **R1:** Responds to 5 N normal, 1 N outward. Loose connection under inward forces (identifiable through automated testing; replacement can be loaded without human intervention).
- **F1, F2:** Little response in tested force range (stiff).
- **A1, A2:** Large responses but marked loading/unloading hysteresis due to adhesive properties (sticking to surfaces). Surface adhesion potentially beneficial for grasping small objects — additional selection axis.
- **B1, Z1:** Respond only at specific transducer locations — unaffected by inward forces.
- **H1:** Responds only to deformations moving internal magnets — unaffected by outward forces.
- **Q1:** Appears linear in all directions but noisy due to loose connections — excluded from further analysis.

### 6.3 Human Touch Responsivity

- AC sensors with 10 kHz currents (A1, A2, F1, F2, G1) strongly respond to light human contact via electrical coupling.
- DC sensors show little or no difference to human touch.
- **R1:** No human-touch response (insulating silicone outer layer).
- **F1, F2:** Strong human-touch response + weak insulated force response — ideal for interactive tasks without stimuli decoupling.
- **Dual-finger interactive demo:** F1+F2 enable human direction control of gripper through light touches. Simultaneous touch = "grip" command (AC current path between fingertips produces greater response, recognized via simple thresholding).
- **Magnitude:** Ninefold increase in response to human touches for conductive AC/EIT tips.

### 6.4 Temperature Responsivity

- Many fingertips vary their properties with temperature — mechanism for self-preservation and external heat detection.
- **B1:** Significantly high temperature correlation. Confirmed via contactless heating (soldering iron, no contact) — responsivity governed by velostat material properties. Good choice for force-sensitive tasks requiring damage-preventative temperature reflexes.
- **A1:** Visible temperature response over hundreds of channels.
- Temperature oscillation protocol: 24–38 deg C, 3 cycles, 20-minute period.

### 6.5 Localization

- **A2 dataset:** 1000 random x-y probes within 20 mm diameter circle, 4 mm diameter insulated PLA probe with hemisphere tip, 5 mm normal deformation depth.
- **Z-motion calculation** (accounting for fingertip curvature R = 12.5 mm):
  ```
  z = R - sqrt(R^2 - (x^2 + y^2))
  ```
- **Signal:** 1680-D vector of voltage differences (before vs. during press), ranked via PCA.
- **Neural network:** Feedforward, tanh activation, hidden layers [100, 50, 20], output layer size 2 (x, y predictions). 80:10:10 train:validation:test split. Architecture not optimized — better performance likely achievable.
- **A2 result:** 2.2 mm average error using ~500 channels.
- **G1 result:** 0.88 mm average localization error.
- **Payload delivery demo:** G1 used on one finger to probe expected area and calculate unknown target offset; second finger delivers payload. Demonstrated with 4 letter payloads (E, P, F, L). Target cuboid 5.15 mm side; tube internal 6.5 mm side (tolerates offset errors up to 1.35 mm without correction — less than 50% of any calculated offset).

---

## 7 Demonstrated Tasks

Using the dual-finger gripper, the following tasks were demonstrated:

1. **Fruit picking:** Soft fingertips for delicate contact.
2. **Guided human/robot interaction:** F1+F2 responding to human touch for direction and grip commands.
3. **Contactless temperature responsivity:** B1 detecting heat sources without contact.
4. **Localized payload delivery:** G1 localization correcting unknown target offsets for E-P-F-L letter delivery.
5. **Force control:** Z1 applying target forces based on interactive input from compliant G1 finger. +/-0.3 N accuracy after minimal calibration.
6. **Non-sensorized toolchange:** Soft fingertips swapped for custom "scooper" morphologies to grasp difficult items (e.g., horizontal pen).

---

## 8 Conclusions and Future Directions

- Physically benchmarking robotic components eliminates Sim2Real gap uncertainty. Characterized datasets reflect specific nonlinearities, form factors, fabrication defects, and time dependencies.
- Self-configurability allows multiple fingertips to be automatically tested and selected in quick succession — first example of fully automated and self-configurable soft sensors for task-optimized fingertip benchmarking and selection.
- Future: different filtering stages on each finger of a five-fingered robotic hand, sensor mechanisms changed in real time.
- Future: fully biodegradable sensorized fingertips for biological specimens (hydrogel fingertips not yet fully biodegradable due to PLA/copper electrode base).
- Localization efficiency: pretrained networks for transfer learning with fewer data points, or analytic predictions.
- Platform and CAD files provided for community to characterize wider range of technologies.

---

## 9 Implications for OPT

### 9.1 Sensor Modeling

- Do not treat fingertip behavior as a single stiffness scalar. Model direction-dependent compliance and hysteresis.
- Distinguish low-dimensional force sensors (N1: clean single-channel, H1: 3-axis directional) from high-dimensional skin sensors (G1/A1/A2: 1680 channels, rich but model-heavy).
- Sensor mechanical properties act as information filters — the sensor model must account for this.
- N1's analytical pneumatic model corresponds to the paper's clean, near-linear single-channel response.
- A2's MLP surrogate model addresses the complex nonlinear, hysteretic, multi-channel responses.

### 9.2 Task-Driven Optimization

- Select tip type by objective: compliant for delicate contact, stable for force tracking, conductive for localization.
- Multi-finger grippers benefit from heterogeneous fingertip selection, not identical tips.
- The paper's 5 characterization axes map directly to OPT's fitness evaluation dimensions.

### 9.3 Lifecycle and Adaptability

- Include lifecycle adaptation in design: replace/reconfigure tips rather than committing to one permanent sensor.
- Automated toolchange (22 s) supports runtime fingertip swapping within optimization loops.
- Sim2Real: physical benchmarking eliminates uncertainty that purely simulated characterization cannot resolve.

### 9.4 Material-Specific Parameters

| Fingertip | Key Param for OPT Modeling |
|-----------|---------------------------|
| N1 | Chamber volume, pressure-force linearity, single-channel sensitivity |
| B1 | Velostat piezoresistive response, temperature cross-sensitivity |
| G1 | Hydrogel viscoelasticity, 0.88 mm localization, biodegradable cycling |
| A1/A2 | Organogel adhesion, MBA-dependent stiffness (0.3 vs 0.6 wt%), hysteresis loop shape |
| F1/F2 | Conductive TPU rigidity threshold (2 mm vs 0.5 mm wall), human-touch dominance |
| T2 | Gradient-shift anisotropy (compliant pad + rigid base), biomimetic structure |

---

## 10 Citation

Hardman D, Dai B, Guan Q, Georgopoulou A, Iida F, Hughes J. Automated Benchmarking of Variable-Property Soft Robotic Fingertips to Enable Task-Optimized Sensor Selection. *Adv Sci.* 2026; 13(15): e09991. doi:10.1002/advs.202509991.

## See Also

> See [Sensor Modeling](../design/sensor-modeling.md) for how these sensor families are implemented in OPT.
> See [N1 Equation Sheet](n1-equation-sheet.md) for the mathematical contract of the N1 family.

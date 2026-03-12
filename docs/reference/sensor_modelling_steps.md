# Dexterous Robot Simulator: Task-Optimized Sensor Modeling Plan

**Reference Paper:** *Automated Benchmarking of Variable-Property Soft Robotic Fingertips to Enable Task-Optimized Sensor Selection (Hardman et al., 2025)*  
**Goal:** Model 15 distinct soft, multimodal robotic fingertips in a fast, RL-compatible rigid/soft body simulator (e.g., Isaac Sim, MuJoCo) despite severe real-world data scarcity (1 run per axis for most sensors).

## 1. Global Simulation Architecture

Due to the extreme diversity of sensing modalities (EIT, Hall effect, pneumatic, FSR) and a lack of dense real-world data, a unified "one-size-fits-all" neural network approach will fail. Instead, the simulator will use a **Hybrid Modeling Architecture**:

*   **Base Geometry:** All 15 fingertips share the exact same collision mesh: A 25mm diameter cylinder terminating in a 12.5mm radius hemisphere.
*   **Toolchange Penalty:** For RL optimization, equipping a new sensor requires a discrete action `[0-14]` and incurs a hardcoded **22-second simulated time penalty** to prevent unrealistic rapid swapping.
*   **Discarded Sensor:** `Q1` (Capacitive) is omitted from modeling due to documented loose connections and noisy responses in the source paper.

The remaining 14 sensors are split into 4 specific modeling groups based on their physics and data availability.

---

## Group 1: Data-Driven Neural Surrogates
**Sensors:** `A2` (Organogel), `G1` (Hydrogel)  
**Sensing Type:** Electrical Impedance Tomography (EIT) - 1680 Channels  
**Data Availability:** **High** (1000-probe dataset over 185 mins provided in paper's supplementary material).

### Implementation Plan
Because we have dense localization data for these two sensors, we can train Neural Networks directly on the real-world data.
1. **Data Prep:** Extract the 1000-probe dataset. Use PCA to reduce the 1680 voltage channels to the top $N$ most responsive components (as done in the paper).
2. **Train MLP:** Train a PyTorch Multi-Layer Perceptron (MLP). 
   * *Inputs:* `[Contact_X, Contact_Y, Contact_Depth_Z]` 
   * *Outputs:* `[Top N PCA Voltage Channels]`
3. **Sim Integration:** During simulation, when the physics engine detects a collision on the `A2` or `G1` mesh, extract the local contact coordinate and penetration depth. Pass this to the frozen PyTorch MLP to instantly generate the simulated EIT signal.

---

## Group 2: "Sim2Sim" Digital Twin Surrogates
**Sensors:** `A1` (Organogel), `F1` (Stiff Conductive TPU), `F2` (Soft Conductive TPU), `R1` (Layered Shell)  
**Sensing Type:** EIT / Conductive Shells - 1680 Channels  
**Data Availability:** **Low** (1 run per axis: Normal, Inward, Outward).

### Implementation Plan
Direct NN training will heavily overfit to the 3 axes. We must generate synthetic data using a high-fidelity offline physics solver.
1. **Offline FEM Setup:** Create a high-fidelity Finite Element Method (FEM) model of the fingertip in SOFA framework or COMSOL.
2. **Material Calibration:** Use an optimization algorithm (e.g., CMA-ES) to tweak the FEM's hyperelastic parameters (Young's Modulus, Poisson ratio) until the simulated Normal/Inward/Outward force-displacement curves perfectly match the single real-world run from the paper's dataset.
3. **Synthetic Data Generation:** Script the calibrated FEM solver to randomly probe the virtual fingertip 50,000 times at various angles, geometries (spheres, edges), and shear forces, mapping node deformation to conductivity changes.
4. **Train Surrogate NN:** Train a PyTorch MLP on this massive synthetic dataset, identical to the Group 1 architecture. Load this lightweight NN into Isaac/MuJoCo.

---

## Group 3: Analytical Physics-Based Models
**Sensors:** `N1` (Pneumatic), `B1` (Velostat FSR), `Z1` (FSR), `H1` (Hall Effect)  
**Sensing Type:** DC / Low Channel Count (1 to 3 channels)  
**Data Availability:** **Low** (1 run per axis), but physically deterministic.

### Implementation Plan
No NNs required. We use simulator states combined with standard physics equations, using the 1D real-world runs purely to fit scalar coefficients.

*   **N1 (Pneumatic - 1 Channel):**
    *   *Sim Setup:* Track the total volume of the deformable fingertip mesh.
    *   *Math:* Use Boyle's Law ($P \propto 1/V$). Calculate $\Delta V$ upon contact.
    *   *Calibration:* Use the single real-world curve to find the linear mapping coefficient between simulated $\Delta V$ and the sensor's pressure/voltage output.
*   **B1 & Z1 (FSR Tactels - 2 Channels):**
    *   *Sim Setup:* Define virtual spherical "hitboxes" under the skin (Tip and 90°/45° offsets).
    *   *Math:* When the physics engine reports a contact force vector intersecting a hitbox, apply a logarithmic curve fit: $Signal = A \cdot \ln(Force_{normal} + 1) + B$.
    *   *Calibration:* Fit constants $A$ and $B$ to the real-world Normal force curve. Output 0 if contact misses the hitbox.
*   **H1 (Hall Effect - 3 Channels):**
    *   *Sim Setup:* Place a rigid "dummy" point mass inside the soft fingertip mesh. 
    *   *Math:* As the finger deforms, track the 3D displacement vector $(dx, dy, dz)$ of the dummy mass relative to the base. Apply the magnetic inverse-cube law ($\propto 1/r^3$) to simulate the Hall effect reading.
    *   *Calibration:* Scale the $X, Y, Z$ limits to match the max values of the Normal, Inward, and Outward real-world runs.

---

## Group 4: Passive Mechanical Models
**Sensors:** `P1` (Solid Silicone), `P2` (Hollow Silicone), `T1` (Isotropic TPU), `T2` (Anisotropic TPU)  
**Sensing Type:** None (Mechanical Impedance only)  
**Data Availability:** **Low** (Force-displacement curves).

### Implementation Plan
These exist solely to provide specific mechanical filtering (stiffness/compliance) to the environment.
*   **P1, P2, T1:** Model as standard soft bodies or tuned spring-mass grids. Tune spatial stiffness in the physics engine to match the real-world 1D curves.
*   **T2 (Anisotropic):** The paper notes T2 behaves like a human finger (compliant pad, rigid bone). Model this as a two-body system: A highly compliant outer sphere connected via a spring-damper to a stiff inner cylinder. Tune the transition point (the "kink" in its force-displacement graph) to match the provided data.

---

## 5. Multimodal Environmental Overlays (Temperature & Human Touch)

To simulate the multimodal capabilities of these sensors (Fig 5 in the paper), we overlay heuristic modifications based on environmental tags.

**Human Capacitive Touch (`A1, A2, F1, F2, G1`):**
*   *Environment Tag:* Add a boolean property `is_human = True` to specific objects/actors in the RL environment.
*   *Logic:* If a contact occurs with an `is_human` object, inject a flat, high-amplitude voltage spike (derived from Fig 5a's mean response) across the EIT channels, overriding standard force responses.

**Temperature (`B1, A1`):**
*   *Environment Tag:* Add a scalar `Temperature` property to objects (default = 24°C).
*   *Logic:* For `B1` and `A1`, apply a linear baseline shift to the sensor output based on $\Delta T_{obj}$ using the correlation factor calculated from Fig 5c in the paper.

---

## Phase 1: Initial Implementation (The V1 Prototype)

To establish the simulator's core infrastructure, we will begin with three sensors that provide maximum variety (one Passive, one DC, one AC) while requiring the least amount of complex modeling.

### 1. The Baseline Mechanical Filter: `P1` (Solid Silicone)
**Category:** Passive
**Why this one:** `P1` establishes the baseline physics pipeline. It forces us to correctly set up the 25mm cylinder/hemisphere geometry and calibrate the physics engine's soft-body solver without the distraction of signal processing.
*   **Physics Setup:** Import the standard 3D collision mesh. Define it as a soft body (using FleX, Warp, or MuJoCo's soft extensions).
*   **Calibration:** Extract the `P1` Normal, Inward, and Outward force-displacement curves from Figure 3b. Tune the material properties (Young's Modulus, Poisson's ratio, damping) until the simulator's force feedback matches these curves.
*   **Signal Output:** None. Returns an empty array `[]`.

### 2. The Simple Analytical Sensor: `N1` (Pneumatic)
**Category:** DC Sensor (1 Channel)
**Why this one:** `N1` introduces sensor outputs using a globally mapped, mathematically simple behavior. It is highly compliant and responds cleanly and linearly to force.
*   **Physics Setup:** Use the same soft-body geometry as `P1`, but lower the stiffness to match `N1`'s highly compliant force-displacement curve.
*   **Signal Model (Analytical):** Since it's a pneumatic chamber, the sensor output is directly proportional to volumetric compression.
*   **Implementation Steps:**
    1. Query the physics engine for the deepest point of penetration/deformation $d_z$ (or calculate $\Delta \text{Volume}$ of the mesh).
    2. Look at the `N1` force-responsivity data (Figure 4c / Video S1).
    3. Fit a simple linear or low-order polynomial curve: $Voltage = m \cdot d_z + c$.
    4. Code the `N1` plugin to return `[Voltage]` based purely on this equation at runtime.

### 3. The High-Dimensional Multimodal Sensor: `A2` (Organogel)
**Category:** AC/EIT Sensor (1680 Channels)
**Why this one:** `A2` introduces the hardest element—high-dimensional data and multimodality—but is uniquely easy to implement because the paper provides a rich **1000-probe random contact dataset** for it, bypassing the need for FEM synthetic data generation. It also "sticks to surfaces" (adhesion) and acts as a human-touch capacitive sensor.
*   **Physics Setup:** Set stiffness to match the `A2` curves (very soft). Add a high surface friction/adhesion parameter in the physics engine to replicate the sticky behavior noted in Section 3.2.
*   **Signal Model (Data-Driven Neural Surrogate):**
    1. Download the 1000-probe dataset for `A2` from the supplementary materials.
    2. Run PCA (Principal Component Analysis) on the 1680 channels to extract the top $K$ components (e.g., $K=50$).
    3. Train a lightweight PyTorch MLP offline.
       * *Inputs (3):* `[local_contact_x, local_contact_y, deformation_depth_z]`
       * *Outputs (K):* `[PCA_Component_1 ... PCA_Component_K]`
*   **Implementation Steps:**
    1. Load the frozen `.pt` model into the simulator's `A2` plugin.
    2. On collision, extract the local `(x, y, z)` coordinate of the contact point relative to the fingertip's center. Pass this to the MLP.
    3. Apply the **Multimodal Overlay**: Check if the collided object has the `is_human = True` tag. If so, apply the massive uniform voltage spike documented in Figure 5a to the output array.

---
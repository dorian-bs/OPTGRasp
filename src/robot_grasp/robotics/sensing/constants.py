"""Pure constants for tactile sensing models, presets, and material profiles.

Role in runtime architecture:
    Single source of truth for sensor family taxonomy, tip geometry, material
    profile catalogs, and calibration curve data consumed by the sensing
    subsystem and its dependents.
Key collaborators:
    - ``robot_grasp.robotics.sensing.calibration`` (uses calibration curves)
    - ``robot_grasp.robotics.sensing.defaults`` (re-exports everything)
Invariants and safety constraints:
    - This module is pure data: no functions, no side-effects.
    - Values here define the physical envelope; changing them alters
      calibration behavior downstream.
"""

# ---------------------------------------------------------------------------
# Sensor models and family taxonomy
# ---------------------------------------------------------------------------

# Canonical model names and available options
DEFAULT_SENSOR_MODEL = "ideal"
DEFAULT_TACTILE_SENSOR_MODEL = "N1"
SENSOR_MODEL_OPTIONS = ("ideal", "P1", "N1", "A2", "R1", "D1", "H1")

PASSIVE_SENSOR_FAMILIES = {"P1"}
ANALYTICAL_SENSOR_FAMILIES = {"N1"}
SURROGATE_SENSOR_FAMILIES = {"A2"}
RESISTIVE_SENSOR_FAMILIES = {"R1"}
PIEZOELECTRIC_SENSOR_FAMILIES = {"D1"}
HALL_SENSOR_FAMILIES = {"H1"}
MODELED_SENSOR_FAMILIES = (
    PASSIVE_SENSOR_FAMILIES
    | ANALYTICAL_SENSOR_FAMILIES
    | SURROGATE_SENSOR_FAMILIES
    | RESISTIVE_SENSOR_FAMILIES
    | PIEZOELECTRIC_SENSOR_FAMILIES
    | HALL_SENSOR_FAMILIES
)
# Families accepted by tip XML injection (includes IDEAL explicitly).
INJECTABLE_TIP_SENSOR_FAMILIES = MODELED_SENSOR_FAMILIES | {"IDEAL"}
_PROCESSOR_BY_IMPLEMENTED_MODEL = {
    "P1": "passive",
    "N1": "analytical",
    "A2": "surrogate",
    "R1": "resistive",
    "D1": "piezoelectric",
    "H1": "hall",
}

SENSOR_FAMILY_DEFAULTS = {
    "passive_families": PASSIVE_SENSOR_FAMILIES,
    "analytical_families": ANALYTICAL_SENSOR_FAMILIES,
    "surrogate_families": SURROGATE_SENSOR_FAMILIES,
    "resistive_families": RESISTIVE_SENSOR_FAMILIES,
    "piezoelectric_families": PIEZOELECTRIC_SENSOR_FAMILIES,
    "hall_families": HALL_SENSOR_FAMILIES,
    "modeled_families": MODELED_SENSOR_FAMILIES,
    "injectable_tip_families": INJECTABLE_TIP_SENSOR_FAMILIES,
    "processor_by_implemented_model": _PROCESSOR_BY_IMPLEMENTED_MODEL,
}

# RGBA (0–255) plot colors for each sensor family; used by the UI to keep
# family curves visually consistent across all optimization plots.
SENSOR_FAMILY_COLORS = {
    "ideal": (180, 180, 180, 255),  # neutral gray
    "P1":    ( 70, 140, 230, 255),  # blue  — passive elastomeric
    "N1":    (230, 130,  30, 255),  # orange — analytical pneumatic
    "A2":    ( 60, 195,  90, 255),  # green  — MLP surrogate
    "R1":    (220,  60,  60, 255),  # red    — piezoresistive FSR
    "D1":    (170,  80, 220, 255),  # purple — piezoelectric PVDF
    "H1":    ( 40, 200, 210, 255),  # cyan   — Hall-effect magnetic
}

# Generic sensor runtime defaults
DEFAULT_SENSOR_CHANNEL = 0
DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED = True
DEFAULT_SENSOR_SYNC_ALL_TIPS = True
DEFAULT_SENSOR_MODEL_STRICT_MODE = False

# Tip morphology backend defaults
TIP_BODY_TYPE_FLEXCOMP = "flexcomp"
TIP_BODY_TYPE_BASIC_SOFT = "basic_soft"
TIP_BODY_TYPE_OPTIONS = (
    TIP_BODY_TYPE_FLEXCOMP,
    TIP_BODY_TYPE_BASIC_SOFT,
)
DEFAULT_TIP_BODY_TYPE = TIP_BODY_TYPE_BASIC_SOFT

# ---------------------------------------------------------------------------
# Tip contact and material profile defaults
# ---------------------------------------------------------------------------

# Tip material-profile defaults (single source for elasticity and contact tuning).
TIP_MATERIAL_PROFILE_BALANCED = "balanced"
TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL = "passive_structural"
TIP_MATERIAL_PROFILE_FORCE_TRACKING = "force_tracking"
TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC = "soft_biomimetic"
TIP_MATERIAL_PROFILE_HUMAN_TOUCH = "human_touch"

TIP_MATERIAL_PROFILE_OPTIONS = (
    TIP_MATERIAL_PROFILE_BALANCED,
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH,
)
DEFAULT_TIP_MATERIAL_PROFILE = TIP_MATERIAL_PROFILE_BALANCED

TIP_MATERIAL_PROFILE_PARAMS = {
    TIP_MATERIAL_PROFILE_BALANCED: {
        "young": "2.4e4",
        "damping": "0.06",
        "poisson": "0.35",
        "friction": "1.35 0.2 0.0003",
        "conaffinity": "1",
    },
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL: {
        "young": "3.2e4",
        "damping": "0.07",
        "poisson": "0.34",
        "friction": "1.4 0.22 0.00035",
        "conaffinity": "1",
    },
    TIP_MATERIAL_PROFILE_FORCE_TRACKING: {
        "young": "5e4",
        "damping": "0.08",
        "poisson": "0.36",
        "friction": "1.6 0.28 0.00045",
        "conaffinity": "1",
    },
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC: {
        "young": "1e4",
        "damping": "0.09",
        "poisson": "0.42",
        "friction": "1.05 0.08 0.00015",
        "conaffinity": "1",
    },
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH: {
        "young": "7.5e3",
        "damping": "0.1",
        "poisson": "0.45",
        "friction": "1.9 0.35 0.0006",
        "conaffinity": "1",
    },
}

TIP_MATERIAL_PROFILE_BY_FAMILY = {
    "IDEAL": TIP_MATERIAL_PROFILE_BALANCED,
    "P1": TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    "N1": TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    "A2": TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
    "R1": TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    "D1": TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    "H1": TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
}

_TIP_MATERIAL_PROFILE_ALIASES = {
    TIP_MATERIAL_PROFILE_BALANCED: {"balanced", "ideal"},
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL: {
        "passive_structural",
        "p1",
        "r1",
    },
    TIP_MATERIAL_PROFILE_FORCE_TRACKING: {
        "force_tracking",
        "n1",
        "d1",
    },
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC: {
        "soft_biomimetic",
        "a2",
        "h1",
    },
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH: {"human_touch"},
}

_TIP_BODY_ALIASES = {
    TIP_BODY_TYPE_FLEXCOMP: {"flexcomp"},
    TIP_BODY_TYPE_BASIC_SOFT: {"basic_soft"},
}

DEFAULT_SENSOR_SIGN_MODE = "normalized"
DEFAULT_SENSOR_SIGN_MODE_FALLBACK = "raw"
SENSOR_SIGN_MODE_ITEMS = ("raw", "normalized")
SENSOR_SIGN_MODES = {"raw", "normalized"}

# Baseline context defaults
DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C = 25.0
DEFAULT_SENSOR_CONTEXT_HUMAN_TOUCH = False
DEFAULT_SENSOR_CONTEXT_COMPRESSION_DEPTH_M = 0.0

BENCHMARK_MODE_IDEAL = "ideal"
BENCHMARK_MODE_PASSIVE = "passive"
BENCHMARK_MODE_ANALYTICAL = "analytical"
BENCHMARK_MODE_SURROGATE = "surrogate"
BENCHMARK_MODE_RESISTIVE = "resistive"
BENCHMARK_MODE_PIEZOELECTRIC = "piezoelectric"
BENCHMARK_MODE_HALL = "hall"

# Analytical (N1) defaults
DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M = 3000.0
DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V = 0.0
DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M = 3000.0
DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2 = 0.0
DEFAULT_ANALYTICAL_MIN_VOLTAGE_V = 0.0
DEFAULT_ANALYTICAL_MAX_VOLTAGE_V = None
DEFAULT_ANALYTICAL_FORCE_DEADZONE_N = 0.02
DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO = 1.05
DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND = 0.9
DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S = 0.02

# Surrogate (A2) defaults
DEFAULT_SURROGATE_ARTIFACT_REL_PATH = "data/sensor_models/surrogate/A2_surrogate.npz"
DEFAULT_SURROGATE_OUTPUT_DIM = 32
DEFAULT_SURROGATE_INPUT_SCALE_XY_M = 0.01
DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M = 0.004
DEFAULT_SURROGATE_OUTPUT_SCALE = 1.0
DEFAULT_SURROGATE_SCALAR_MODE = "l2"
DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N = 3e-4

# Passive mechanical (P1) defaults
DEFAULT_P1_YOUNG_MODULUS_PA = 3.2e4  # Pa, from passive_structural material profile
DEFAULT_P1_CONTACT_FREQUENCY_HZ = 500.0  # Hz, nominal contact sampling rate
DEFAULT_P1_REFERENCE_FREQUENCY_HZ = 500.0  # Hz, reference frequency for alpha normalization
DEFAULT_P1_COMPLIANCE_REFERENCE_PA = 1.4e4  # Pa, tuned for alpha ~0.70 at default E
DEFAULT_P1_HYSTERESIS_LOSS_FRACTION = 0.12  # Fraction of energy lost in loading/unloading
DEFAULT_P1_SATURATION_CEILING_N = 20.0  # N, soft-clamp ceiling for material-dependent saturation

# Piezoresistive FSR (R1) defaults.
# Quantum-tunneling conductive polymer: R = R0 / (1 + (F / F_ref)^alpha).
# Readout via voltage divider with a fixed series resistor against V_cc.
DEFAULT_R1_R0_OHMS = 1.0e6              # Ohm, no-load resistance of the polymer
DEFAULT_R1_R_FIXED_OHMS = 1.0e4         # Ohm, divider series resistor
DEFAULT_R1_V_CC_V = 5.0                 # V, supply voltage
DEFAULT_R1_ALPHA = 0.85                 # power-law exponent for the F -> R relation
DEFAULT_R1_F_REF_N = 1.0                # N, reference force normalising the power law
DEFAULT_R1_HYSTERESIS_FRACTION = 0.05   # fraction reducing alpha on unloading
DEFAULT_R1_NOISE_V_RMS = 0.0            # V, additive white noise std-dev (0 = deterministic)
DEFAULT_R1_MIN_VOLTAGE_V = 0.0
DEFAULT_R1_MAX_VOLTAGE_V = 5.0

# Piezoelectric PVDF (D1) defaults.
# Charge source Q = d33 * F * n in parallel with sensor capacitance C_s and
# leakage resistance R_i, giving high-pass behaviour with tau = R_i * C_s.
DEFAULT_D1_D33_PCN = 25.0               # pC/N, longitudinal piezoelectric coefficient (PVDF-typical)
DEFAULT_D1_C_S_NF = 1.5                 # nF, sensor capacitance
DEFAULT_D1_R_I_GOHM = 10.0              # GOhm, leakage resistance (sets tau)
DEFAULT_D1_N_STACK = 1                  # number of stacked elements
DEFAULT_D1_NOISE_V_RMS = 0.0            # V, additive white noise std-dev
DEFAULT_D1_MIN_VOLTAGE_V = -10.0
DEFAULT_D1_MAX_VOLTAGE_V = 10.0
DEFAULT_D1_INTEGRATOR_LEAK_TAU_S = 0.5  # s, leaky integrator time-constant for infer_force fallback

# Hall-effect (H1) magnetic tactile defaults.
# Embedded dipole magnet displaced through an elastomer; B field at the Hall
# element follows dipole law: B ~ mu0 * m / r^3 along the axis.
DEFAULT_H1_MAGNET_MOMENT_AM2 = 0.05     # A*m^2, dipole magnetic moment
DEFAULT_H1_REST_OFFSET_M = 4.0e-3       # m, undeformed magnet-to-Hall distance (z0)
DEFAULT_H1_K_HALL_V_PER_T = 50.0        # V/T, Hall sensor sensitivity
DEFAULT_H1_K_ELAST_N_PER_M = 5000.0     # N/m, normal elastomer stiffness mapping force <-> compression
DEFAULT_H1_LATERAL_K_N_PER_M = 2500.0   # N/m, lateral stiffness used to back out (x,y) from contact_xy
DEFAULT_H1_NOISE_T_RMS = 0.0            # T, Hall-element field noise std-dev
DEFAULT_H1_MIN_VOLTAGE_V = -15.0
DEFAULT_H1_MAX_VOLTAGE_V = 15.0

# Default tip parameter presets used by `presets.py`
DEFAULT_TIP_LENGTH_M = 0.06
DEFAULT_TIP_DIAMETER_M = 0.025
DEFAULT_TIP_CENTER_RATIO = 1.0
DEFAULT_TOUCH_SITE_RATIO = 1.0
DEFAULT_FLEX_BASE_LENGTH_RATIO = 0.5
DEFAULT_FLEX_TOUCH_OFFSET_M = 0.02
DEFAULT_CAVITY_POS_RATIO = 0.075
DEFAULT_RING_Z_RATIO = 1.0
DEFAULT_TIP_SITE_RADIUS_RATIO = 2
DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO = 0.128
DEFAULT_A2_SURFACE_X_RADIUS_RATIO = 0.32
DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO = 0.104
DEFAULT_TIP_DISTAL_LINK_MASS = "0.018"
DEFAULT_TIP_SOFT_MASS = "0.012"
DEFAULT_TIP_SHAPE = "mesh"
DEFAULT_TIP_DOF = "trilinear"
DEFAULT_TIP_DIM = "3"
DEFAULT_TIP_MESH_SCALE = "0.01 0.01 0.01"
DEFAULT_TIP_ORIGIN = "0 0 1.875"
DEFAULT_TIP_COUNT = "6 6 12"
DEFAULT_TIP_SPACING = "0.005 0.005 0.0035"
DEFAULT_TIP_FLEX_RADIUS = "0.00"

# Contact calibration defaults used for material-to-MuJoCo conversion.
DEFAULT_CONTACT_CALIBRATION_TIMESTEP_S = 0.002
DEFAULT_CONTACT_CALIBRATION_EFFECTIVE_MASS_KG = float(DEFAULT_TIP_SOFT_MASS)
DEFAULT_CONTACT_CALIBRATION_INDENTATION_RATIO = 0.08

# Piecewise-linear calibration curves. Inputs are normalized scalars in [0, 1].
CONTACT_IMPEDANCE_CALIBRATION_CURVES = {
    "solref_time": ((0.0, 0.046), (0.32, 0.034), (0.68, 0.021), (1.0, 0.012)),
    "solref_dampratio": ((0.0, 0.62), (0.28, 0.88), (0.62, 1.14), (1.0, 1.4)),
    "solimp_a": ((0.0, 0.76), (0.45, 0.86), (1.0, 0.96)),
    "solimp_b": ((0.0, 0.9), (0.45, 0.955), (1.0, 0.99)),
    "solimp_c": ((0.0, 0.0059), (0.42, 0.0037), (1.0, 0.0012)),
    "solimp_d": ((0.0, 0.82), (0.44, 0.61), (1.0, 0.4)),
}

# Calibrated bounds over the supported material envelope and default geometry.
CONTACT_IMPEDANCE_CALIBRATION_RANGE = {
    "young_min": 1e3,
    "young_max": 2e5,
    "damping_min": 0.0,
    "damping_max": 0.35,
    "poisson_min": 0.0,
    "poisson_max": 0.49,
}

DEFAULT_P1_TIP_YOUNG = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL]["young"]
DEFAULT_P1_TIP_DAMPING = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL]["damping"]
DEFAULT_N1_TIP_YOUNG = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_FORCE_TRACKING]["young"]
DEFAULT_N1_TIP_DAMPING = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_FORCE_TRACKING]["damping"]
DEFAULT_A2_TIP_YOUNG = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC]["young"]
DEFAULT_A2_TIP_DAMPING = TIP_MATERIAL_PROFILE_PARAMS[TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC]["damping"]

# ---------------------------------------------------------------------------
# Grouped defaults sections (canonical read API)
# ---------------------------------------------------------------------------

SENSOR_MODEL_DEFAULTS = {
    "default_sensor_model": DEFAULT_SENSOR_MODEL,
    "default_tactile_sensor_model": DEFAULT_TACTILE_SENSOR_MODEL,
    "sensor_model_options": SENSOR_MODEL_OPTIONS,
    "default_sensor_channel": DEFAULT_SENSOR_CHANNEL,
    "default_sensor_saturation_limits_enabled": DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED,
    "default_sensor_sync_all_tips": DEFAULT_SENSOR_SYNC_ALL_TIPS,
    "default_sensor_sign_mode": DEFAULT_SENSOR_SIGN_MODE,
    "default_sensor_sign_mode_fallback": DEFAULT_SENSOR_SIGN_MODE_FALLBACK,
    "sensor_sign_mode_items": SENSOR_SIGN_MODE_ITEMS,
}

TIP_BACKEND_DEFAULTS = {
    "default_tip_body_type": DEFAULT_TIP_BODY_TYPE,
    "tip_body_type_options": TIP_BODY_TYPE_OPTIONS,
    "default_tip_material_profile": DEFAULT_TIP_MATERIAL_PROFILE,
    "tip_material_profile_options": TIP_MATERIAL_PROFILE_OPTIONS,
    "contact_calibration_timestep_s": DEFAULT_CONTACT_CALIBRATION_TIMESTEP_S,
    "contact_calibration_effective_mass_kg": DEFAULT_CONTACT_CALIBRATION_EFFECTIVE_MASS_KG,
    "contact_calibration_indentation_ratio": DEFAULT_CONTACT_CALIBRATION_INDENTATION_RATIO,
}

TIP_GEOMETRY_DEFAULTS = {
    "tip_length_m": DEFAULT_TIP_LENGTH_M,
    "tip_diameter_m": DEFAULT_TIP_DIAMETER_M,
    "tip_center_ratio": DEFAULT_TIP_CENTER_RATIO,
    "touch_site_ratio": DEFAULT_TOUCH_SITE_RATIO,
    "flex_base_length_ratio": DEFAULT_FLEX_BASE_LENGTH_RATIO,
    "flex_touch_offset_m": DEFAULT_FLEX_TOUCH_OFFSET_M,
    "cavity_pos_ratio": DEFAULT_CAVITY_POS_RATIO,
    "ring_z_ratio": DEFAULT_RING_Z_RATIO,
    "tip_site_radius_ratio": DEFAULT_TIP_SITE_RADIUS_RATIO,
    "n1_cavity_site_radius_ratio": DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO,
    "a2_surface_x_radius_ratio": DEFAULT_A2_SURFACE_X_RADIUS_RATIO,
    "a2_surface_site_radius_ratio": DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO,
    "tip_distal_link_mass": DEFAULT_TIP_DISTAL_LINK_MASS,
    "tip_soft_mass": DEFAULT_TIP_SOFT_MASS,
    "tip_shape": DEFAULT_TIP_SHAPE,
    "tip_dof": DEFAULT_TIP_DOF,
    "tip_dim": DEFAULT_TIP_DIM,
    "tip_mesh_scale": DEFAULT_TIP_MESH_SCALE,
    "tip_origin": DEFAULT_TIP_ORIGIN,
    "tip_count": DEFAULT_TIP_COUNT,
    "tip_spacing": DEFAULT_TIP_SPACING,
    "tip_flex_radius": DEFAULT_TIP_FLEX_RADIUS,
}

ANALYTICAL_SENSOR_DEFAULTS = {
    "stiffness_n_per_m": DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
    "voltage_bias_v": DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V,
    "voltage_gain_v_per_m": DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M,
    "voltage_quadratic_v_per_m2": DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2,
    "min_voltage_v": DEFAULT_ANALYTICAL_MIN_VOLTAGE_V,
    "max_voltage_v": DEFAULT_ANALYTICAL_MAX_VOLTAGE_V,
    "force_deadzone_n": DEFAULT_ANALYTICAL_FORCE_DEADZONE_N,
    "depth_force_consistency_ratio": DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO,
    "depth_force_blend": DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND,
    "depth_dynamics_tau_s": DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S,
}

SURROGATE_SENSOR_DEFAULTS = {
    "artifact_rel_path": DEFAULT_SURROGATE_ARTIFACT_REL_PATH,
    "output_dim": DEFAULT_SURROGATE_OUTPUT_DIM,
    "input_scale_xy_m": DEFAULT_SURROGATE_INPUT_SCALE_XY_M,
    "input_scale_depth_m": DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M,
    "output_scale": DEFAULT_SURROGATE_OUTPUT_SCALE,
    "scalar_mode": DEFAULT_SURROGATE_SCALAR_MODE,
    "force_to_depth_m_per_n": DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N,
}

PASSIVE_MECHANICAL_SENSOR_DEFAULTS = {
    "young_modulus_pa": DEFAULT_P1_YOUNG_MODULUS_PA,
    "contact_frequency_hz": DEFAULT_P1_CONTACT_FREQUENCY_HZ,
    "compliance_reference_pa": DEFAULT_P1_COMPLIANCE_REFERENCE_PA,
    "hysteresis_loss_fraction": DEFAULT_P1_HYSTERESIS_LOSS_FRACTION,
    "saturation_ceiling_n": DEFAULT_P1_SATURATION_CEILING_N,
}

PIEZORESISTIVE_SENSOR_DEFAULTS = {
    "r0_ohms": DEFAULT_R1_R0_OHMS,
    "r_fixed_ohms": DEFAULT_R1_R_FIXED_OHMS,
    "v_cc_v": DEFAULT_R1_V_CC_V,
    "alpha": DEFAULT_R1_ALPHA,
    "f_ref_n": DEFAULT_R1_F_REF_N,
    "hysteresis_fraction": DEFAULT_R1_HYSTERESIS_FRACTION,
    "noise_v_rms": DEFAULT_R1_NOISE_V_RMS,
    "min_voltage_v": DEFAULT_R1_MIN_VOLTAGE_V,
    "max_voltage_v": DEFAULT_R1_MAX_VOLTAGE_V,
}

PIEZOELECTRIC_SENSOR_DEFAULTS = {
    "d33_pcn": DEFAULT_D1_D33_PCN,
    "c_s_nf": DEFAULT_D1_C_S_NF,
    "r_i_gohm": DEFAULT_D1_R_I_GOHM,
    "n_stack": DEFAULT_D1_N_STACK,
    "noise_v_rms": DEFAULT_D1_NOISE_V_RMS,
    "min_voltage_v": DEFAULT_D1_MIN_VOLTAGE_V,
    "max_voltage_v": DEFAULT_D1_MAX_VOLTAGE_V,
    "integrator_leak_tau_s": DEFAULT_D1_INTEGRATOR_LEAK_TAU_S,
}

HALL_SENSOR_DEFAULTS = {
    "magnet_moment_am2": DEFAULT_H1_MAGNET_MOMENT_AM2,
    "rest_offset_m": DEFAULT_H1_REST_OFFSET_M,
    "k_hall_v_per_t": DEFAULT_H1_K_HALL_V_PER_T,
    "k_elast_n_per_m": DEFAULT_H1_K_ELAST_N_PER_M,
    "lateral_k_n_per_m": DEFAULT_H1_LATERAL_K_N_PER_M,
    "noise_t_rms": DEFAULT_H1_NOISE_T_RMS,
    "min_voltage_v": DEFAULT_H1_MIN_VOLTAGE_V,
    "max_voltage_v": DEFAULT_H1_MAX_VOLTAGE_V,
}

SENSOR_CONTEXT_DEFAULTS = {
    "temperature_c": DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C,
    "human_touch": DEFAULT_SENSOR_CONTEXT_HUMAN_TOUCH,
    "compression_depth_m": DEFAULT_SENSOR_CONTEXT_COMPRESSION_DEPTH_M,
}

TIP_PROFILE_DEFAULTS = {
    "material_profile_by_family": TIP_MATERIAL_PROFILE_BY_FAMILY,
}

DEFAULTS_SECTIONS = {
    "sensor_model": SENSOR_MODEL_DEFAULTS,
    "sensor_family": SENSOR_FAMILY_DEFAULTS,
    "tip_backend": TIP_BACKEND_DEFAULTS,
    "tip_geometry": TIP_GEOMETRY_DEFAULTS,
    "tip_profile_defaults": TIP_PROFILE_DEFAULTS,
    "tip_material_profiles": TIP_MATERIAL_PROFILE_PARAMS,
    "tip_material_profile_by_family": TIP_MATERIAL_PROFILE_BY_FAMILY,
    "passive_mechanical": PASSIVE_MECHANICAL_SENSOR_DEFAULTS,
    "analytical": ANALYTICAL_SENSOR_DEFAULTS,
    "surrogate": SURROGATE_SENSOR_DEFAULTS,
    "piezoresistive": PIEZORESISTIVE_SENSOR_DEFAULTS,
    "piezoelectric": PIEZOELECTRIC_SENSOR_DEFAULTS,
    "hall": HALL_SENSOR_DEFAULTS,
    "context": SENSOR_CONTEXT_DEFAULTS,
}

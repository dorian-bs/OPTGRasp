"""Runtime module for robot_grasp.ui.runtime.shared.defaults.

Role in runtime architecture:
    Defines cross-thread runtime state contracts shared between UI and physics threads.
Key collaborators:
    - `robot_grasp.robotics.control.defaults`
    - `robot_grasp.robotics.sensing.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


import robot_grasp.robotics.control.defaults as control_defaults
import robot_grasp.robotics.sensing.defaults as sensor_defaults
import math
from copy import deepcopy

# Generic runtime
DEFAULT_MODE = "run"
DEFAULT_XML_FILE = ""
DEFAULT_SCENARIO_ID = "squeeze_hold"
DEFAULT_SCENARIO_END_TIME_S = 8.0
SCENARIO_END_TIME_MIN_S = 0.25
SCENARIO_END_TIME_MAX_S = 60.0
DEFAULT_SCENARIO_MAX_FORCE_N = 1.0
SCENARIO_MAX_FORCE_MIN_N = 0.05
SCENARIO_MAX_FORCE_MAX_N = 25.0
SCENARIO_TARGET_FORCE_SIGN_CONTRACT = "signed_symmetric"
DEFAULT_SCENARIO_CUTOFF_PAUSE_OFFSET_S = 0.05
DEFAULT_GRAVITY_SCALE = 1.0
GRAVITY_SCALE_MIN = 0.10
GRAVITY_SCALE_MAX = 2.00

# Simulation noise defaults
DEFAULT_SENSOR_NOISE_TYPE = "none"
SENSOR_NOISE_TYPE_ITEMS = ("none", "white", "pink", "brown", "quantization", "impulse")
SENSOR_NOISE_TYPES = set(SENSOR_NOISE_TYPE_ITEMS)
DEFAULT_SENSOR_NOISE_SCALE = 0.0
SENSOR_NOISE_SCALE_MIN = 0.0
SENSOR_NOISE_SCALE_MAX = 3.0
DEFAULT_SENSOR_NOISE_MASTER_ENABLED = False

# Multi-component sensor noise model used by the UI/runtime.
# Keep this set concise to avoid overlapping/redundant components.
SENSOR_NOISE_COMPONENT_KEYS = ("white", "pink", "quantization", "impulse")
SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED = {
    "white": False,
    "pink": False,
    "quantization": False,
    "impulse": False,
}
SENSOR_NOISE_COMPONENT_DEFAULT_SCALE = {
    "white": 0.0,
    "pink": 0.0,
    "quantization": 0.0,
    "impulse": 0.0,
}
SENSOR_NOISE_COMPONENT_LABELS = {
    "white": "White Noise",
    "pink": "Pink Noise",
    "quantization": "Quantization",
    "impulse": "Impulse Spikes",
}
SENSOR_NOISE_COMPONENT_DESCRIPTIONS = {
    "white": "Broadband random jitter from electronics/ADC noise.",
    "pink": "Low-frequency drift/flicker commonly seen in real sensing chains.",
    "quantization": "Step-like ADC resolution and discretization artifacts.",
    "impulse": "Occasional outlier spikes from contact bursts or EMI.",
}

DEFAULT_OBJECT_NOISE_SCALE = 0.0
OBJECT_NOISE_SCALE_MIN = 0.0
OBJECT_NOISE_SCALE_MAX = 1.0

# Grasped-object material presets (Setup panel).
OBJECT_MATERIAL_PRESET_BALANCED = "balanced"
OBJECT_MATERIAL_PRESET_GRIPPY_SOFT = "grippy_soft"
OBJECT_MATERIAL_PRESET_SLIPPERY_HARD = "slippery_hard"
OBJECT_MATERIAL_PRESET_HUMAN_TOUCH = "human_touch"
OBJECT_MATERIAL_PRESET_OPTIONS = (
    OBJECT_MATERIAL_PRESET_BALANCED,
    OBJECT_MATERIAL_PRESET_GRIPPY_SOFT,
    OBJECT_MATERIAL_PRESET_SLIPPERY_HARD,
    OBJECT_MATERIAL_PRESET_HUMAN_TOUCH,
)
DEFAULT_OBJECT_MATERIAL_PRESET = OBJECT_MATERIAL_PRESET_BALANCED
OBJECT_MATERIAL_PRESET_PARAMS = {
    OBJECT_MATERIAL_PRESET_BALANCED: {
        "friction": "0.10 0.05 0.001",
        "solref": "0.025 1",
        "solimp": "0.93 0.97 0.0015 0.5 2",
    },
    OBJECT_MATERIAL_PRESET_GRIPPY_SOFT: {
        "friction": "0.55 0.08 0.003",
        "solref": "0.040 0.95",
        "solimp": "0.90 0.96 0.0020 0.5 2",
    },
    OBJECT_MATERIAL_PRESET_SLIPPERY_HARD: {
        "friction": "0.04 0.01 0.0002",
        "solref": "0.012 1.20",
        "solimp": "0.95 0.99 0.0010 0.5 2",
    },
    OBJECT_MATERIAL_PRESET_HUMAN_TOUCH: {
        "friction": "0.28 0.06 0.002",
        "solref": "0.030 1.00",
        "solimp": "0.92 0.98 0.0015 0.5 2",
    },
}


def canonical_object_material_preset(preset_name):
    """Execute canonical object material preset."""
    raw = str(preset_name or "").strip().lower()
    if raw in {"", "default", "base", "balanced"}:
        return DEFAULT_OBJECT_MATERIAL_PRESET
    if raw in {"grippy", "soft_grippy", "grippy_soft"}:
        return OBJECT_MATERIAL_PRESET_GRIPPY_SOFT
    if raw in {"slippery", "hard_slippery", "slippery_hard"}:
        return OBJECT_MATERIAL_PRESET_SLIPPERY_HARD
    if raw in {"human", "human_touch", "skin_like"}:
        return OBJECT_MATERIAL_PRESET_HUMAN_TOUCH
    if raw in set(OBJECT_MATERIAL_PRESET_OPTIONS):
        return raw
    return DEFAULT_OBJECT_MATERIAL_PRESET


def object_material_preset_params(preset_name):
    """Execute object material preset params."""
    canonical = canonical_object_material_preset(preset_name)
    return dict(OBJECT_MATERIAL_PRESET_PARAMS.get(canonical, OBJECT_MATERIAL_PRESET_PARAMS[DEFAULT_OBJECT_MATERIAL_PRESET]))


def _clip_object_material_continuous(young, damping, poisson):
    y = float(min(max(float(young), OPT_YOUNG_MIN), OPT_YOUNG_MAX))
    d = float(min(max(float(damping), OPT_DAMPING_MIN), OPT_DAMPING_MAX))
    p = float(min(max(float(poisson), OPT_POISSON_MIN), OPT_POISSON_MAX))
    return y, d, p


def object_material_params_from_continuous(young, damping, poisson):
    """Map continuous material-style params to stable MuJoCo contact params.

    This is used by optimization runtime overrides only. Manual setup keeps preset behavior.
    """
    y, d, p = _clip_object_material_continuous(young, damping, poisson)

    yn = float((y - OPT_YOUNG_MIN) / max(1e-9, (OPT_YOUNG_MAX - OPT_YOUNG_MIN)))
    dn = float((d - OPT_DAMPING_MIN) / max(1e-9, (OPT_DAMPING_MAX - OPT_DAMPING_MIN)))
    pn = float((p - OPT_POISSON_MIN) / max(1e-9, (OPT_POISSON_MAX - OPT_POISSON_MIN)))

    # Friction components (slide, torsion, roll).
    mu_slide = float(min(max(0.04 + 0.46 * pn + 0.08 * (1.0 - yn), 0.03), 0.70))
    mu_torsion = float(min(max(0.01 + 0.09 * dn, 0.005), 0.12))
    mu_roll = float(min(max(0.0002 + 0.0030 * (0.45 * dn + 0.55 * pn), 0.0001), 0.0045))

    # solref: (timeconst, damping ratio-ish second term).
    solref_tc = float(min(max(0.045 - 0.030 * yn + 0.004 * (1.0 - dn), 0.010), 0.055))
    solref_damp = float(min(max(0.85 + 0.40 * dn, 0.80), 1.35))

    # solimp: first 3 terms vary; tail remains stable defaults.
    solimp0 = float(min(max(0.88 + 0.10 * (1.0 - yn), 0.86), 0.98))
    solimp1 = float(min(max(0.94 + 0.05 * (1.0 - yn) + 0.01 * dn, 0.93), 0.995))
    solimp2 = float(min(max(0.0010 + 0.0022 * dn, 0.0008), 0.0040))

    return {
        "friction": f"{mu_slide:.4f} {mu_torsion:.4f} {mu_roll:.5f}",
        "solref": f"{solref_tc:.4f} {solref_damp:.3f}",
        "solimp": f"{solimp0:.3f} {solimp1:.3f} {solimp2:.4f} 0.5 2",
    }


def object_material_continuous_from_preset(preset_name):
    """Execute object material continuous from preset."""
    canonical = canonical_object_material_preset(preset_name)
    # Anchor presets to continuous search-space defaults.
    if canonical == OBJECT_MATERIAL_PRESET_GRIPPY_SOFT:
        return {
            "young": float(OPT_YOUNG_MIN + 0.22 * (OPT_YOUNG_MAX - OPT_YOUNG_MIN)),
            "damping": float(OPT_DAMPING_MIN + 0.82 * (OPT_DAMPING_MAX - OPT_DAMPING_MIN)),
            "poisson": float(OPT_POISSON_MIN + 0.72 * (OPT_POISSON_MAX - OPT_POISSON_MIN)),
        }
    if canonical == OBJECT_MATERIAL_PRESET_SLIPPERY_HARD:
        return {
            "young": float(OPT_YOUNG_MIN + 0.88 * (OPT_YOUNG_MAX - OPT_YOUNG_MIN)),
            "damping": float(OPT_DAMPING_MIN + 0.18 * (OPT_DAMPING_MAX - OPT_DAMPING_MIN)),
            "poisson": float(OPT_POISSON_MIN + 0.18 * (OPT_POISSON_MAX - OPT_POISSON_MIN)),
        }
    if canonical == OBJECT_MATERIAL_PRESET_HUMAN_TOUCH:
        return {
            "young": float(OPT_YOUNG_MIN + 0.36 * (OPT_YOUNG_MAX - OPT_YOUNG_MIN)),
            "damping": float(OPT_DAMPING_MIN + 0.56 * (OPT_DAMPING_MAX - OPT_DAMPING_MIN)),
            "poisson": float(OPT_POISSON_MIN + 0.52 * (OPT_POISSON_MAX - OPT_POISSON_MIN)),
        }
    return {
        "young": float(OPT_YOUNG_MIN + 0.52 * (OPT_YOUNG_MAX - OPT_YOUNG_MIN)),
        "damping": float(OPT_DAMPING_MIN + 0.46 * (OPT_DAMPING_MAX - OPT_DAMPING_MIN)),
        "poisson": float(OPT_POISSON_MIN + 0.44 * (OPT_POISSON_MAX - OPT_POISSON_MIN)),
    }

# Controller/profile naming
DEFAULT_CONTROLLER_CONFIG_NAME = "default_config"
DEFAULT_CONTROLLER_CONFIG_FILENAME = f"{DEFAULT_CONTROLLER_CONFIG_NAME}.json"
DEFAULT_SETUP_RECIPE_NAME = "default_setup_recipe"
DEFAULT_SETUP_RECIPE_FILENAME = f"{DEFAULT_SETUP_RECIPE_NAME}.json"

# Controller mode/type
DEFAULT_CONTROLLER_TYPE = control_defaults.DEFAULT_CONTROLLER_TYPE
CONTROLLER_TYPE_ITEMS = control_defaults.CONTROLLER_TYPE_ITEMS
CONTROLLER_TYPES = control_defaults.CONTROLLER_TYPES
DEFAULT_CONTROL_MODE = control_defaults.DEFAULT_CONTROL_MODE
DEFAULT_FORCE_COMMAND_MODE = control_defaults.DEFAULT_FORCE_COMMAND_MODE
CONTROL_MODE_ITEMS = control_defaults.CONTROL_MODE_ITEMS
FORCE_COMMAND_MODE_ITEMS = control_defaults.FORCE_COMMAND_MODE_ITEMS
CONTROL_MODES = control_defaults.CONTROL_MODES
FORCE_COMMAND_MODES = control_defaults.FORCE_COMMAND_MODES

CONTROL_PASSTHROUGH_DEFAULTS = {
    "default_controller_type": DEFAULT_CONTROLLER_TYPE,
    "controller_type_items": CONTROLLER_TYPE_ITEMS,
    "controller_types": CONTROLLER_TYPES,
    "default_control_mode": DEFAULT_CONTROL_MODE,
    "default_force_command_mode": DEFAULT_FORCE_COMMAND_MODE,
    "control_mode_items": CONTROL_MODE_ITEMS,
    "force_command_mode_items": FORCE_COMMAND_MODE_ITEMS,
    "control_modes": CONTROL_MODES,
    "force_command_modes": FORCE_COMMAND_MODES,
}

# Main commands and sign conventions
DEFAULT_TARGET_FORCE = control_defaults.DEFAULT_TARGET_FORCE
DEFAULT_POSITION_TARGET = control_defaults.DEFAULT_POSITION_TARGET
DEFAULT_LIFT_TARGET = control_defaults.DEFAULT_LIFT_TARGET
DEFAULT_LIFT_TARGET_MIN = control_defaults.DEFAULT_LIFT_TARGET_MIN
DEFAULT_LIFT_TARGET_MAX = control_defaults.DEFAULT_LIFT_TARGET_MAX
DEFAULT_SENSOR_SIGN_MODE = sensor_defaults.DEFAULT_SENSOR_SIGN_MODE
DEFAULT_SENSOR_SIGN_MODE_FALLBACK = sensor_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK
SENSOR_SIGN_MODE_ITEMS = sensor_defaults.SENSOR_SIGN_MODE_ITEMS
SENSOR_SIGN_MODES = sensor_defaults.SENSOR_SIGN_MODES

SENSING_PASSTHROUGH_DEFAULTS = {
    "default_sensor_sign_mode": DEFAULT_SENSOR_SIGN_MODE,
    "default_sensor_sign_mode_fallback": DEFAULT_SENSOR_SIGN_MODE_FALLBACK,
    "sensor_sign_mode_items": SENSOR_SIGN_MODE_ITEMS,
    "sensor_sign_modes": SENSOR_SIGN_MODES,
    "default_sensor_saturation_limits_enabled": sensor_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED,
    "default_sensor_sync_all_tips": sensor_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS,
}

# Sensor model options
DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED = sensor_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED
DEFAULT_SENSOR_SYNC_ALL_TIPS = sensor_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS
DEFAULT_SENSOR_MODEL_STRICT_MODE = False
DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED = True
# lpf: simple first-order smoothing.
# abg: bounded alpha-beta-gamma estimator (position/velocity/acceleration state).
# robust_lpf: CMA-safe bounded innovation + slew-limited low-pass update.
CONTROLLER_INPUT_FILTER_METHOD_ITEMS = ("lpf", "abg", "robust_lpf")
CONTROLLER_INPUT_FILTER_METHODS = set(CONTROLLER_INPUT_FILTER_METHOD_ITEMS)
DEFAULT_CONTROLLER_INPUT_FILTER_METHOD = "lpf"
DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD = "lpf"
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD = "abg"
DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA = 0.2
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA = 0.8
DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA = DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA
CONTROLLER_INPUT_FILTER_ALPHA_MIN = 0.01
CONTROLLER_INPUT_FILTER_ALPHA_MAX = 1.0
DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA = 0.10
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA = 0.18
DEFAULT_CONTROLLER_INPUT_FILTER_BETA = DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA
CONTROLLER_INPUT_FILTER_BETA_MIN = 0.0
CONTROLLER_INPUT_FILTER_BETA_MAX = 1.0
DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA = 0.01
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA = 0.02
DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA = DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA
CONTROLLER_INPUT_FILTER_GAMMA_MIN = 0.0
CONTROLLER_INPUT_FILTER_GAMMA_MAX = 1.0
DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ = 75.0
DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ = 50.0
DEFAULT_CONTROLLER_SAMPLING_RATE_HZ = DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ
CONTROLLER_SAMPLING_RATE_MIN_HZ = 20
CONTROLLER_SAMPLING_RATE_MAX_HZ = 120.0

# PID defaults and bounds
DEFAULT_PID_KP = control_defaults.DEFAULT_PID_KP
DEFAULT_PID_KI = control_defaults.DEFAULT_PID_KI
DEFAULT_PID_KD = control_defaults.DEFAULT_PID_KD
DEFAULT_PID_KP_MIN = control_defaults.DEFAULT_PID_KP_MIN
DEFAULT_PID_KP_MAX = control_defaults.DEFAULT_PID_KP_MAX
DEFAULT_PID_KI_MIN = control_defaults.DEFAULT_PID_KI_MIN
DEFAULT_PID_KI_MAX = control_defaults.DEFAULT_PID_KI_MAX
DEFAULT_PID_KD_MIN = control_defaults.DEFAULT_PID_KD_MIN
DEFAULT_PID_KD_MAX = control_defaults.DEFAULT_PID_KD_MAX

# MPC defaults and bounds
DEFAULT_MPC_Q = control_defaults.DEFAULT_MPC_Q
DEFAULT_MPC_R = control_defaults.DEFAULT_MPC_R
MPC_Q_MIN = control_defaults.MPC_Q_MIN
MPC_Q_MAX = control_defaults.MPC_Q_MAX
MPC_Q_LOG10_MIN = math.log10(MPC_Q_MIN)
MPC_Q_LOG10_MAX = math.log10(MPC_Q_MAX)
MPC_R_MIN = control_defaults.MPC_R_MIN
MPC_R_MAX = control_defaults.MPC_R_MAX
MPC_R_LOG10_MIN = math.log10(MPC_R_MIN)
MPC_R_LOG10_MAX = math.log10(MPC_R_MAX)
DEFAULT_MPC_LF = control_defaults.DEFAULT_MPC_LF
DEFAULT_MPC_LD = control_defaults.DEFAULT_MPC_LD
DEFAULT_MPC_HORIZON = control_defaults.DEFAULT_MPC_HORIZON
MPC_LF_MIN = control_defaults.MPC_LF_MIN
MPC_LF_MAX = control_defaults.MPC_LF_MAX
MPC_LD_MIN = control_defaults.MPC_LD_MIN
MPC_LD_MAX = control_defaults.MPC_LD_MAX
MPC_HORIZON_MIN = control_defaults.MPC_HORIZON_MIN
MPC_HORIZON_MAX = control_defaults.MPC_HORIZON_MAX

# Generic controller bounds
DEFAULT_OUT_LIMIT = control_defaults.DEFAULT_OUT_LIMIT
DEFAULT_MAX_VEL = control_defaults.DEFAULT_MAX_VEL
DEFAULT_PRE_CONTACT_VELOCITY_SCALE = control_defaults.FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE
PRE_CONTACT_VELOCITY_SCALE_MIN = 0.05
PRE_CONTACT_VELOCITY_SCALE_MAX = 2.0

# Topology defaults
DEFAULT_TOPOLOGY_PROX_WEIGHT = 0.4
DEFAULT_TOPOLOGY_DIST_WEIGHT = 0.6
DEFAULT_TOPOLOGY_BALANCE_GAIN = 0.12
DEFAULT_TOPOLOGY_CROSS_COUPLING = 0.05

# Render defaults
DEFAULT_RENDER_W = 400
DEFAULT_RENDER_H = 400

# Camera defaults (runtime)
DEFAULT_CAMERA_MODE = "auto"
DEFAULT_CAMERA_ID = 0
DEFAULT_CAMERA_AZIMUTH = -90.0
DEFAULT_CAMERA_ELEVATION = -15.0
DEFAULT_CAMERA_DISTANCE = 0.5
DEFAULT_CAMERA_LOOKAT_X = 0.0
DEFAULT_CAMERA_LOOKAT_Y = 0.0
DEFAULT_CAMERA_LOOKAT_Z = 0.05

# Camera defaults used for setup-recipe payloads (preserve current behavior)
DEFAULT_RECIPE_CAMERA_AZIMUTH = -90.0
DEFAULT_RECIPE_CAMERA_ELEVATION = -18.0
DEFAULT_RECIPE_CAMERA_DISTANCE = 0.6
DEFAULT_RECIPE_CAMERA_LOOKAT_X = 0.0
DEFAULT_RECIPE_CAMERA_LOOKAT_Y = 0.0
DEFAULT_RECIPE_CAMERA_LOOKAT_Z = 0.10

# Plot defaults and bounds
DEFAULT_PLOT_TIME_WINDOW = 6.0
DEFAULT_PLOT_FULL_HISTORY = False
DEFAULT_PLOT_SHOW_LEGENDS = True
DEFAULT_PLOT_AUTO_PAD_RATIO = 0.10
PLOT_AUTO_PAD_RATIO_MIN = 0.0
PLOT_AUTO_PAD_RATIO_MAX = 0.6
DEFAULT_PLOT_LAYOUT_PRESET = "all"
PLOT_LAYOUT_PRESET_ITEMS = ("all", "control", "sensors", "force", "position", "validation")
PLOT_LAYOUT_PRESETS = {"all", "control", "sensors", "force", "position", "validation"}
PLOT_HISTORY_MAX_POINTS = 10000
OPTIMIZATION_HISTORY_MAX_POINTS = 500
RUNTIME_SAMPLE_QUEUE_MAXLEN = 2048
DEBUG_PANEL_REFRESH_VISIBLE_HZ = 4.0
DEBUG_PANEL_REFRESH_HIDDEN_HZ = 0.5
PLOT_REFRESH_VISIBLE_HZ = 120.0
PLOT_REFRESH_HIDDEN_HZ = 8.0
MANUAL_TELEMETRY_PUBLISH_HZ = 120.0

# Axis defaults
DEFAULT_FORCE_AUTO_YLIM = True
DEFAULT_FORCE_Y_MIN = -1.0
DEFAULT_FORCE_Y_MAX = 6.0
DEFAULT_ADC_AUTO_YLIM = True
DEFAULT_ADC_Y_MIN = 0.0
DEFAULT_ADC_Y_MAX = 4500.0
DEFAULT_TORQUE_AUTO_YLIM = True
DEFAULT_TORQUE_Y_MIN = -1.0
DEFAULT_TORQUE_Y_MAX = 1.0
DEFAULT_DIAG_AUTO_YLIM = True
DEFAULT_DIAG_Y_MIN = -0.7
DEFAULT_DIAG_Y_MAX = 0.7

def mpc_r_to_log10(value):
    """Convert a linear R value to clamped log10 slider space."""

    try:
        linear = float(value)
    except (TypeError, ValueError):
        linear = float(DEFAULT_MPC_R)
    linear = max(float(MPC_R_MIN), min(float(MPC_R_MAX), linear))
    return float(math.log10(linear))


def mpc_r_from_log10(log10_value):
    """Convert a log10 slider value to clamped linear R."""

    try:
        slider = float(log10_value)
    except (TypeError, ValueError):
        slider = float(mpc_r_to_log10(DEFAULT_MPC_R))
    slider = max(float(MPC_R_LOG10_MIN), min(float(MPC_R_LOG10_MAX), slider))
    linear = 10.0 ** slider
    return float(max(float(MPC_R_MIN), min(float(MPC_R_MAX), linear)))


def mpc_q_to_log10(value):
    """Convert a linear Q value to clamped log10 slider space."""

    try:
        linear = float(value)
    except (TypeError, ValueError):
        linear = float(DEFAULT_MPC_Q)
    linear = max(float(MPC_Q_MIN), min(float(MPC_Q_MAX), linear))
    return float(math.log10(linear))


def mpc_q_from_log10(log10_value):
    """Convert a log10 slider value to clamped linear Q."""

    try:
        slider = float(log10_value)
    except (TypeError, ValueError):
        slider = float(mpc_q_to_log10(DEFAULT_MPC_Q))
    slider = max(float(MPC_Q_LOG10_MIN), min(float(MPC_Q_LOG10_MAX), slider))
    linear = 10.0 ** slider
    return float(max(float(MPC_Q_MIN), min(float(MPC_Q_MAX), linear)))

# Plot visibility defaults
DEFAULT_SHOW_FORCE_PLOT = True
DEFAULT_SHOW_ADC_PLOT = True
DEFAULT_SHOW_TORQUE_PLOT = True
DEFAULT_SHOW_DIAG_PLOT = True
DEFAULT_SHOW_FORCE_LOCATION_PLOT = True
DEFAULT_SHOW_OPTIMIZATION_EVOLUTION_PLOT = False
DEFAULT_SHOW_OPTIMIZATION_STAR_PLOT = False

# 2x2 dashboard slot assignments. Each slot selects a plot key.
PLOT_SLOT_KEYS = ("slot_1", "slot_2", "slot_3", "slot_4")
DEFAULT_PLOT_SLOT_ASSIGNMENTS = {
    "slot_1": "force",
    "slot_2": "adc",
    "slot_3": "torque",
    "slot_4": "diag",
}

# Optimization defaults
DEFAULT_OPTIMIZATION_POPULATION_SIZE = 8
DEFAULT_OPTIMIZATION_PARALLEL_WORKERS = 1
DEFAULT_OPTIMIZATION_GENERATIONS = 40
DEFAULT_OPTIMIZATION_EVAL_DURATION_S = 2.0
DEFAULT_OPTIMIZATION_TARGET_FORCE = 1.5
DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO = 0.15
DEFAULT_OPTIMIZATION_ELITE_COUNT = 2
OPTIMIZATION_POPULATION_SIZE_MIN = 2
OPTIMIZATION_POPULATION_SIZE_MAX = 64
OPTIMIZATION_PARALLEL_WORKERS_MIN = 1
OPTIMIZATION_GENERATIONS_MIN = 1
OPTIMIZATION_GENERATIONS_MAX = 200
OPTIMIZATION_EVAL_DURATION_MIN_S = 0.25
OPTIMIZATION_EVAL_DURATION_MAX_S = 15.0
OPTIMIZATION_MUTATION_STD_RATIO_MIN = 0.0
OPTIMIZATION_MUTATION_STD_RATIO_MAX = 1.0
OPTIMIZATION_ELITE_COUNT_MIN = 1
OPTIMIZATION_RESULT_TOP_K = 10
DEFAULT_OPTIMIZATION_SEED = 0
DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE = 1.0
OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN = 0.25
OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX = 22.0
DEFAULT_OPTIMIZATION_STAR_HISTORY_COUNT = 5
OPTIMIZATION_STAR_HISTORY_COUNT_MIN = 1
OPTIMIZATION_STAR_HISTORY_COUNT_MAX = 20
DEFAULT_OPTIMIZATION_RENDER_DECOUPLE = True
DEFAULT_OPTIMIZATION_RENDER_MAX_FPS = 20.0
OPTIMIZATION_RENDER_MAX_FPS_MIN = 1.0
OPTIMIZATION_RENDER_MAX_FPS_MAX = 120.0
OPTIMIZATION_FIDELITY_PROFILE_ITEMS = ("faithful", "balanced", "throughput", "optimization")
OPTIMIZATION_FIDELITY_PROFILES = set(OPTIMIZATION_FIDELITY_PROFILE_ITEMS)
DEFAULT_OPTIMIZATION_FIDELITY_PROFILE = "faithful"
DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT = True
DEFAULT_OPTIMIZATION_ALGORITHM = "cmaes_cov"
OPTIMIZATION_ALGORITHM_ITEMS = ("ga_elite", "cmaes_cov")

DEFAULT_OPTIMIZATION_CMA_STEP_SCALE = 0.35
OPTIMIZATION_CMA_STEP_SCALE_MIN = 0.05
OPTIMIZATION_CMA_STEP_SCALE_MAX = 3.0
DEFAULT_OPTIMIZATION_CMA_MEAN_LR = 0.60
OPTIMIZATION_CMA_MEAN_LR_MIN = 0.05
OPTIMIZATION_CMA_MEAN_LR_MAX = 1.0
DEFAULT_OPTIMIZATION_CMA_COV_LR = 0.30
OPTIMIZATION_CMA_COV_LR_MIN = 0.01
OPTIMIZATION_CMA_COV_LR_MAX = 1.0
DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC = 0.35
OPTIMIZATION_CMA_ELITE_FRAC_MIN = 0.05
OPTIMIZATION_CMA_ELITE_FRAC_MAX = 0.9
DEFAULT_OPTIMIZATION_CMA_COV_REG = 1e-5
OPTIMIZATION_CMA_COV_REG_MIN = 1e-8
OPTIMIZATION_CMA_COV_REG_MAX = 1e-2
DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB = 0.20
OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN = 0.0
OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX = 1.0

DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT = 1.0
OPTIMIZATION_FITNESS_ERROR_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_ERROR_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT = 0.35
OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT = 0.60
OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT = 0.20
OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_STABILITY_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT = 0.05
OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT_MAX = 5.0
DEFAULT_OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT = 0.0
OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT = 0.15
OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S = 0.05
OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MIN = 0.0
OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MAX = 5.0

OPT_YOUNG_MIN = 1e3
OPT_YOUNG_MAX = 2e5
OPT_DAMPING_MIN = 0.0
OPT_DAMPING_MAX = 0.35
OPT_POISSON_MIN = 0.0
OPT_POISSON_MAX = 0.49

DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER = True
DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL = True
DEFAULT_OPTIMIZATION_MATERIAL_MODE = "continuous"
DEFAULT_OPTIMIZATION_MATERIAL_PRESETS = "balanced, force_tracking, human_touch"
DEFAULT_OPTIMIZATION_MATERIAL_FIXED_FAMILY = "balanced"
DEFAULT_OPTIMIZATION_SENSOR_FAMILIES_TEXT = "ideal, N1"
DEFAULT_OPTIMIZATION_CONTROLLER_GENES_TEXT = (
    "controller_type,pid_kp,pid_ki,pid_kd,mpc_q,mpc_r,mpc_lf,mpc_ld,mpc_horizon,pre_contact_velocity_scale,"
    "controller_sampling_rate_hz,controller_input_filter_alpha,controller_input_filter_method,"
    "controller_input_filter_beta,controller_input_filter_gamma"
)
DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS = True
DEFAULT_OPTIMIZATION_FIXED_SENSOR_FAMILY = "auto"
DEFAULT_OPTIMIZATION_CONTROLLER_TYPES = str(DEFAULT_CONTROLLER_TYPE)
DEFAULT_OPTIMIZATION_PID_KP_MIN = DEFAULT_PID_KP_MIN
DEFAULT_OPTIMIZATION_PID_KP_MAX = DEFAULT_PID_KP_MAX
DEFAULT_OPTIMIZATION_PID_KI_MIN = DEFAULT_PID_KI_MIN
DEFAULT_OPTIMIZATION_PID_KI_MAX = DEFAULT_PID_KI_MAX
DEFAULT_OPTIMIZATION_PID_KD_MIN = DEFAULT_PID_KD_MIN
DEFAULT_OPTIMIZATION_PID_KD_MAX = DEFAULT_PID_KD_MAX
OPTIMIZATION_PID_KP_SEARCH_MIN = 0.0
OPTIMIZATION_PID_KP_SEARCH_MAX = 1e6
OPTIMIZATION_PID_KI_SEARCH_MIN = 0.0
OPTIMIZATION_PID_KI_SEARCH_MAX = 1e6
OPTIMIZATION_PID_KD_SEARCH_MIN = 0.0
OPTIMIZATION_PID_KD_SEARCH_MAX = 1e6
DEFAULT_OPTIMIZATION_MPC_Q_MIN = MPC_Q_MIN
DEFAULT_OPTIMIZATION_MPC_Q_MAX = MPC_Q_MAX
DEFAULT_OPTIMIZATION_MPC_R_MIN = MPC_R_MIN
DEFAULT_OPTIMIZATION_MPC_R_MAX = MPC_R_MAX
OPTIMIZATION_MPC_Q_SEARCH_MIN = 1e-8
OPTIMIZATION_MPC_Q_SEARCH_MAX = 1e9
OPTIMIZATION_MPC_R_SEARCH_MIN = 1e-8
OPTIMIZATION_MPC_R_SEARCH_MAX = 1e9
DEFAULT_OPTIMIZATION_MPC_LF_MIN = MPC_LF_MIN
DEFAULT_OPTIMIZATION_MPC_LF_MAX = MPC_LF_MAX
DEFAULT_OPTIMIZATION_MPC_LD_MIN = MPC_LD_MIN
DEFAULT_OPTIMIZATION_MPC_LD_MAX = MPC_LD_MAX
OPTIMIZATION_MPC_LF_SEARCH_MIN = 0.0
OPTIMIZATION_MPC_LF_SEARCH_MAX = 1e4
OPTIMIZATION_MPC_LD_SEARCH_MIN = 0.0
OPTIMIZATION_MPC_LD_SEARCH_MAX = 1e3
DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN = MPC_HORIZON_MIN
DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX = MPC_HORIZON_MAX
OPTIMIZATION_MPC_HORIZON_SEARCH_MIN = 1
OPTIMIZATION_MPC_HORIZON_SEARCH_MAX = 2000
DEFAULT_OPTIMIZATION_OUT_LIMIT_MIN = 0.05
DEFAULT_OPTIMIZATION_OUT_LIMIT_MAX = 2.0
DEFAULT_OPTIMIZATION_MAX_VEL_MIN = 0.01
DEFAULT_OPTIMIZATION_MAX_VEL_MAX = 0.5
DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ = CONTROLLER_SAMPLING_RATE_MIN_HZ
DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ = CONTROLLER_SAMPLING_RATE_MAX_HZ
OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ = 0.1
OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ = 5000.0
DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN = PRE_CONTACT_VELOCITY_SCALE_MIN
DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX = PRE_CONTACT_VELOCITY_SCALE_MAX
OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MIN = 0.01
OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX = 3.0
DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN = CONTROLLER_INPUT_FILTER_ALPHA_MIN
DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX = CONTROLLER_INPUT_FILTER_ALPHA_MAX
OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN = 0.0
OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX = 1.0
DEFAULT_OPTIMIZATION_INPUT_BETA_MIN = CONTROLLER_INPUT_FILTER_BETA_MIN
DEFAULT_OPTIMIZATION_INPUT_BETA_MAX = CONTROLLER_INPUT_FILTER_BETA_MAX
OPTIMIZATION_INPUT_BETA_SEARCH_MIN = 0.0
OPTIMIZATION_INPUT_BETA_SEARCH_MAX = 1.0
DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN = CONTROLLER_INPUT_FILTER_GAMMA_MIN
DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX = CONTROLLER_INPUT_FILTER_GAMMA_MAX
OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN = 0.0
OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX = 1.0
DEFAULT_OPTIMIZATION_TOPOLOGY_PROX_MIN = 0.0
DEFAULT_OPTIMIZATION_TOPOLOGY_PROX_MAX = 1.0
DEFAULT_OPTIMIZATION_TOPOLOGY_DIST_MIN = 0.0
DEFAULT_OPTIMIZATION_TOPOLOGY_DIST_MAX = 1.0
DEFAULT_OPTIMIZATION_TOPOLOGY_BALANCE_MIN = 0.0
DEFAULT_OPTIMIZATION_TOPOLOGY_BALANCE_MAX = 1.0
DEFAULT_OPTIMIZATION_TOPOLOGY_CROSS_MIN = 0.0
DEFAULT_OPTIMIZATION_TOPOLOGY_CROSS_MAX = 1.0

# Structured groups for easier discovery and direct consumption.
RUNTIME_DEFAULTS = {
    "mode": DEFAULT_MODE,
    "xml_file": DEFAULT_XML_FILE,
    "scenario_id": DEFAULT_SCENARIO_ID,
    "scenario_end_time_s": DEFAULT_SCENARIO_END_TIME_S,
    "scenario_end_time_bounds_s": (SCENARIO_END_TIME_MIN_S, SCENARIO_END_TIME_MAX_S),
    "scenario_max_force_n": DEFAULT_SCENARIO_MAX_FORCE_N,
    "scenario_max_force_bounds_n": (SCENARIO_MAX_FORCE_MIN_N, SCENARIO_MAX_FORCE_MAX_N),
    "scenario_target_force_sign_contract": SCENARIO_TARGET_FORCE_SIGN_CONTRACT,
    "scenario_cutoff_pause_offset_s": DEFAULT_SCENARIO_CUTOFF_PAUSE_OFFSET_S,
    "gravity_scale": DEFAULT_GRAVITY_SCALE,
    "gravity_scale_bounds": (GRAVITY_SCALE_MIN, GRAVITY_SCALE_MAX),
    "sensor_noise_type": DEFAULT_SENSOR_NOISE_TYPE,
    "sensor_noise_type_items": SENSOR_NOISE_TYPE_ITEMS,
    "sensor_noise_scale": DEFAULT_SENSOR_NOISE_SCALE,
    "sensor_noise_scale_bounds": (SENSOR_NOISE_SCALE_MIN, SENSOR_NOISE_SCALE_MAX),
    "sensor_noise_master_enabled": DEFAULT_SENSOR_NOISE_MASTER_ENABLED,
    "sensor_noise_component_keys": SENSOR_NOISE_COMPONENT_KEYS,
    "sensor_noise_component_default_enabled": SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED,
    "sensor_noise_component_default_scale": SENSOR_NOISE_COMPONENT_DEFAULT_SCALE,
    "sensor_noise_component_labels": SENSOR_NOISE_COMPONENT_LABELS,
    "sensor_noise_component_descriptions": SENSOR_NOISE_COMPONENT_DESCRIPTIONS,
    "object_noise_scale": DEFAULT_OBJECT_NOISE_SCALE,
    "object_noise_scale_bounds": (OBJECT_NOISE_SCALE_MIN, OBJECT_NOISE_SCALE_MAX),
    "object_material_preset": DEFAULT_OBJECT_MATERIAL_PRESET,
    "object_material_preset_options": OBJECT_MATERIAL_PRESET_OPTIONS,
    "controller_config_name": DEFAULT_CONTROLLER_CONFIG_NAME,
    "controller_config_filename": DEFAULT_CONTROLLER_CONFIG_FILENAME,
    "setup_recipe_name": DEFAULT_SETUP_RECIPE_NAME,
    "setup_recipe_filename": DEFAULT_SETUP_RECIPE_FILENAME,
}

CONTROL_RUNTIME_DEFAULTS = {
    "controller_type": DEFAULT_CONTROLLER_TYPE,
    "controller_type_items": CONTROLLER_TYPE_ITEMS,
    "control_mode": DEFAULT_CONTROL_MODE,
    "control_mode_items": CONTROL_MODE_ITEMS,
    "target_force": DEFAULT_TARGET_FORCE,
    "position_target": DEFAULT_POSITION_TARGET,
    "lift_target": DEFAULT_LIFT_TARGET,
    "lift_target_bounds": (DEFAULT_LIFT_TARGET_MIN, DEFAULT_LIFT_TARGET_MAX),
    "pre_contact_velocity_scale": DEFAULT_PRE_CONTACT_VELOCITY_SCALE,
    "pre_contact_velocity_scale_bounds": (
        PRE_CONTACT_VELOCITY_SCALE_MIN,
        PRE_CONTACT_VELOCITY_SCALE_MAX,
    ),
    "controller_input_filter_enabled": DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED,
    "controller_input_filter_method": DEFAULT_CONTROLLER_INPUT_FILTER_METHOD,
    "controller_input_filter_method_items": CONTROLLER_INPUT_FILTER_METHOD_ITEMS,
    "controller_input_filter_alpha": DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA,
    "controller_input_filter_alpha_bounds": (
        CONTROLLER_INPUT_FILTER_ALPHA_MIN,
        CONTROLLER_INPUT_FILTER_ALPHA_MAX,
    ),
    "controller_input_filter_beta": DEFAULT_CONTROLLER_INPUT_FILTER_BETA,
    "controller_input_filter_beta_bounds": (
        CONTROLLER_INPUT_FILTER_BETA_MIN,
        CONTROLLER_INPUT_FILTER_BETA_MAX,
    ),
    "controller_input_filter_gamma": DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA,
    "controller_input_filter_gamma_bounds": (
        CONTROLLER_INPUT_FILTER_GAMMA_MIN,
        CONTROLLER_INPUT_FILTER_GAMMA_MAX,
    ),
    "controller_sampling_rate_hz": DEFAULT_CONTROLLER_SAMPLING_RATE_HZ,
    "controller_sampling_rate_bounds_hz": (
        CONTROLLER_SAMPLING_RATE_MIN_HZ,
        CONTROLLER_SAMPLING_RATE_MAX_HZ,
    ),
}

CONTROLLER_TYPE_DEFAULTS = {
    "PID": {
        "sampling_rate_hz": DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ,
        "input_filter_method": DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD,
        "input_filter_alpha": DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA,
        "input_filter_beta": DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA,
        "input_filter_gamma": DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA,
    },
    "MPC": {
        "sampling_rate_hz": DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ,
        "input_filter_method": DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD,
        "input_filter_alpha": DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA,
        "input_filter_beta": DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA,
        "input_filter_gamma": DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA,
    },
}

PLOT_DEFAULTS = {
    "time_window": DEFAULT_PLOT_TIME_WINDOW,
    "full_history": DEFAULT_PLOT_FULL_HISTORY,
    "show_legends": DEFAULT_PLOT_SHOW_LEGENDS,
    "auto_pad_ratio": DEFAULT_PLOT_AUTO_PAD_RATIO,
    "auto_pad_ratio_bounds": (PLOT_AUTO_PAD_RATIO_MIN, PLOT_AUTO_PAD_RATIO_MAX),
    "layout_preset": DEFAULT_PLOT_LAYOUT_PRESET,
    "layout_preset_items": PLOT_LAYOUT_PRESET_ITEMS,
    "layout_presets": PLOT_LAYOUT_PRESETS,
    "slot_keys": PLOT_SLOT_KEYS,
    "slot_assignments": DEFAULT_PLOT_SLOT_ASSIGNMENTS,
    "show_force_plot": DEFAULT_SHOW_FORCE_PLOT,
    "show_adc_plot": DEFAULT_SHOW_ADC_PLOT,
    "show_torque_plot": DEFAULT_SHOW_TORQUE_PLOT,
    "show_diag_plot": DEFAULT_SHOW_DIAG_PLOT,
    "show_force_location_plot": DEFAULT_SHOW_FORCE_LOCATION_PLOT,
    "show_optimization_evolution_plot": DEFAULT_SHOW_OPTIMIZATION_EVOLUTION_PLOT,
    "show_optimization_star_plot": DEFAULT_SHOW_OPTIMIZATION_STAR_PLOT,
}

PLOT_AXIS_DEFAULTS = {
    "force": {
        "auto": DEFAULT_FORCE_AUTO_YLIM,
        "min": DEFAULT_FORCE_Y_MIN,
        "max": DEFAULT_FORCE_Y_MAX,
    },
    "adc": {
        "auto": DEFAULT_ADC_AUTO_YLIM,
        "min": DEFAULT_ADC_Y_MIN,
        "max": DEFAULT_ADC_Y_MAX,
    },
    "torque": {
        "auto": DEFAULT_TORQUE_AUTO_YLIM,
        "min": DEFAULT_TORQUE_Y_MIN,
        "max": DEFAULT_TORQUE_Y_MAX,
    },
    "diag": {
        "auto": DEFAULT_DIAG_AUTO_YLIM,
        "min": DEFAULT_DIAG_Y_MIN,
        "max": DEFAULT_DIAG_Y_MAX,
    },
}

OPTIMIZATION_DEFAULTS = {
    "population_size": DEFAULT_OPTIMIZATION_POPULATION_SIZE,
    "parallel_workers": DEFAULT_OPTIMIZATION_PARALLEL_WORKERS,
    "generations": DEFAULT_OPTIMIZATION_GENERATIONS,
    "eval_duration_s": DEFAULT_OPTIMIZATION_EVAL_DURATION_S,
    "target_force": DEFAULT_OPTIMIZATION_TARGET_FORCE,
    "mutation_std_ratio": DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO,
    "elite_count": DEFAULT_OPTIMIZATION_ELITE_COUNT,
    "algorithm": DEFAULT_OPTIMIZATION_ALGORITHM,
    "runtime_speed_scale": DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE,
    "star_history_count": DEFAULT_OPTIMIZATION_STAR_HISTORY_COUNT,
    "fidelity_profile": DEFAULT_OPTIMIZATION_FIDELITY_PROFILE,
    "use_noisy_measurement": DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT,
    "fitness": {
        "error_weight": DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT,
        "ideal_input_similarity_weight": DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT,
        "overshoot_weight": DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT,
        "stability_weight": DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT,
        "command_effort_weight": DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT,
        "controller_compute_weight": DEFAULT_OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT,
        "noise_quality_weight": DEFAULT_OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT,
        "warmup_skip_s": DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S,
    },
    "cmaes": {
        "step_scale": DEFAULT_OPTIMIZATION_CMA_STEP_SCALE,
        "mean_lr": DEFAULT_OPTIMIZATION_CMA_MEAN_LR,
        "cov_lr": DEFAULT_OPTIMIZATION_CMA_COV_LR,
        "elite_frac": DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC,
        "cov_reg": DEFAULT_OPTIMIZATION_CMA_COV_REG,
        "category_mutation_prob": DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB,
    },
    "runtime_speed_scale_bounds": (
        OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN,
        OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX,
    ),
    "material_bounds": {
        "young": (OPT_YOUNG_MIN, OPT_YOUNG_MAX),
        "damping": (OPT_DAMPING_MIN, OPT_DAMPING_MAX),
        "poisson": (OPT_POISSON_MIN, OPT_POISSON_MAX),
    },
    "controller_coevolution": {
        "enabled": DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER,
        "types": DEFAULT_OPTIMIZATION_CONTROLLER_TYPES,
        "pre_contact_velocity_scale_bounds": (
            DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN,
            DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX,
        ),
        "pid_bounds": {
            "kp": (DEFAULT_OPTIMIZATION_PID_KP_MIN, DEFAULT_OPTIMIZATION_PID_KP_MAX),
            "ki": (DEFAULT_OPTIMIZATION_PID_KI_MIN, DEFAULT_OPTIMIZATION_PID_KI_MAX),
            "kd": (DEFAULT_OPTIMIZATION_PID_KD_MIN, DEFAULT_OPTIMIZATION_PID_KD_MAX),
        },
        "mpc_bounds": {
            "q": (DEFAULT_OPTIMIZATION_MPC_Q_MIN, DEFAULT_OPTIMIZATION_MPC_Q_MAX),
            "r": (DEFAULT_OPTIMIZATION_MPC_R_MIN, DEFAULT_OPTIMIZATION_MPC_R_MAX),
            "lf": (DEFAULT_OPTIMIZATION_MPC_LF_MIN, DEFAULT_OPTIMIZATION_MPC_LF_MAX),
            "ld": (DEFAULT_OPTIMIZATION_MPC_LD_MIN, DEFAULT_OPTIMIZATION_MPC_LD_MAX),
            "horizon": (
                DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN,
                DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX,
            ),
        },
        "filter_bounds": {
            "method_items": CONTROLLER_INPUT_FILTER_METHOD_ITEMS,
            "alpha": (DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN, DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX),
            "beta": (DEFAULT_OPTIMIZATION_INPUT_BETA_MIN, DEFAULT_OPTIMIZATION_INPUT_BETA_MAX),
            "gamma": (DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN, DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX),
        },
    },
}

PID_RUNTIME_DEFAULTS = {
    "kp": DEFAULT_PID_KP,
    "ki": DEFAULT_PID_KI,
    "kd": DEFAULT_PID_KD,
    "kp_bounds": (DEFAULT_PID_KP_MIN, DEFAULT_PID_KP_MAX),
    "ki_bounds": (DEFAULT_PID_KI_MIN, DEFAULT_PID_KI_MAX),
    "kd_bounds": (DEFAULT_PID_KD_MIN, DEFAULT_PID_KD_MAX),
}

MPC_RUNTIME_DEFAULTS = {
    "q": DEFAULT_MPC_Q,
    "r": DEFAULT_MPC_R,
    "q_bounds": (MPC_Q_MIN, MPC_Q_MAX),
    "r_bounds": (MPC_R_MIN, MPC_R_MAX),
    "lf": DEFAULT_MPC_LF,
    "ld": DEFAULT_MPC_LD,
    "lf_bounds": (MPC_LF_MIN, MPC_LF_MAX),
    "ld_bounds": (MPC_LD_MIN, MPC_LD_MAX),
    "horizon": DEFAULT_MPC_HORIZON,
    "horizon_bounds": (MPC_HORIZON_MIN, MPC_HORIZON_MAX),
}

CAMERA_DEFAULTS = {
    "runtime": {
        "mode": DEFAULT_CAMERA_MODE,
        "id": DEFAULT_CAMERA_ID,
        "azimuth": DEFAULT_CAMERA_AZIMUTH,
        "elevation": DEFAULT_CAMERA_ELEVATION,
        "distance": DEFAULT_CAMERA_DISTANCE,
        "lookat": (
            DEFAULT_CAMERA_LOOKAT_X,
            DEFAULT_CAMERA_LOOKAT_Y,
            DEFAULT_CAMERA_LOOKAT_Z,
        ),
    },
    "recipe": {
        "azimuth": DEFAULT_RECIPE_CAMERA_AZIMUTH,
        "elevation": DEFAULT_RECIPE_CAMERA_ELEVATION,
        "distance": DEFAULT_RECIPE_CAMERA_DISTANCE,
        "lookat": (
            DEFAULT_RECIPE_CAMERA_LOOKAT_X,
            DEFAULT_RECIPE_CAMERA_LOOKAT_Y,
            DEFAULT_RECIPE_CAMERA_LOOKAT_Z,
        ),
    },
}

DEFAULTS_SECTIONS = {
    "runtime": RUNTIME_DEFAULTS,
    "control": CONTROL_RUNTIME_DEFAULTS,
    "controller_type": CONTROLLER_TYPE_DEFAULTS,
    "control_passthrough": CONTROL_PASSTHROUGH_DEFAULTS,
    "sensing_passthrough": SENSING_PASSTHROUGH_DEFAULTS,
    "pid": PID_RUNTIME_DEFAULTS,
    "mpc": MPC_RUNTIME_DEFAULTS,
    "camera": CAMERA_DEFAULTS,
    "plot": PLOT_DEFAULTS,
    "plot_axes": PLOT_AXIS_DEFAULTS,
    "optimization": OPTIMIZATION_DEFAULTS,
}


def default_input_filter_alpha_for_controller(controller_type: str) -> float:
    """Return default input filter alpha for a controller token."""

    token = str(controller_type or DEFAULT_CONTROLLER_TYPE).strip().upper()
    if token in CONTROLLER_TYPE_DEFAULTS:
        return float(CONTROLLER_TYPE_DEFAULTS[token]["input_filter_alpha"])
    return float(DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)


def canonical_force_command_mode(mode_name: str) -> str:
    """Return canonical runtime force-command mode token."""

    token = str(mode_name or DEFAULT_FORCE_COMMAND_MODE).strip()
    if token in FORCE_COMMAND_MODES:
        return token
    normalized = token.lower().replace("_", "-").replace(" ", "-")
    if normalized == "closed-loop":
        return DEFAULT_FORCE_COMMAND_MODE
    return DEFAULT_FORCE_COMMAND_MODE


def clamp_scenario_target_force(target_force: float, max_force_n: float) -> float:
    """Clamp scenario target force using explicit signed runtime semantics."""

    force_limit = float(max(0.0, abs(float(max_force_n))))
    target = float(target_force)
    return float(max(-force_limit, min(force_limit, target)))


def canonical_input_filter_method(method_name: str) -> str:
    """Return canonical controller input filter method token."""

    token = str(method_name or DEFAULT_CONTROLLER_INPUT_FILTER_METHOD).strip().lower()
    if token in {"ema", "ewma", "lowpass", "lpf"}:
        return "lpf"
    if token in {"ab", "abf", "abg", "alpha_beta", "alpha-beta", "alpha_beta_gamma", "alpha-beta-gamma"}:
        return "abg"
    if token in {"robust", "robust_lpf", "robust-lpf", "robust_ema", "robust-ema", "huber_ema", "huber-ema", "cma", "cmaes", "cma_safe", "cma-safe"}:
        return "robust_lpf"
    if token in CONTROLLER_INPUT_FILTER_METHODS:
        return token
    return DEFAULT_CONTROLLER_INPUT_FILTER_METHOD


def canonical_optimization_fidelity_profile(profile_name: str) -> str:
    """Return canonical optimization runtime fidelity profile token."""

    token = str(profile_name or DEFAULT_OPTIMIZATION_FIDELITY_PROFILE).strip().lower()
    if token in {"faithful", "realistic", "accuracy", "accurate", "best"}:
        return "faithful"
    if token in {"balanced", "balance", "default", "medium"}:
        return "balanced"
    if token in {"throughput", "fast", "speed", "cheap", "performance"}:
        return "throughput"
    if token in {"optimization", "headless", "batch", "batch_eval"}:
        return "optimization"
    if token in OPTIMIZATION_FIDELITY_PROFILES:
        return token
    return DEFAULT_OPTIMIZATION_FIDELITY_PROFILE


def default_input_filter_method_for_controller(controller_type: str) -> str:
    """Return default controller input filter method for a controller token."""

    token = str(controller_type or DEFAULT_CONTROLLER_TYPE).strip().upper()
    if token in CONTROLLER_TYPE_DEFAULTS:
        return canonical_input_filter_method(CONTROLLER_TYPE_DEFAULTS[token].get("input_filter_method", DEFAULT_CONTROLLER_INPUT_FILTER_METHOD))
    return DEFAULT_CONTROLLER_INPUT_FILTER_METHOD


def default_input_filter_beta_for_controller(controller_type: str) -> float:
    """Return default input filter beta gain for a controller token."""

    token = str(controller_type or DEFAULT_CONTROLLER_TYPE).strip().upper()
    if token in CONTROLLER_TYPE_DEFAULTS:
        return float(CONTROLLER_TYPE_DEFAULTS[token].get("input_filter_beta", DEFAULT_CONTROLLER_INPUT_FILTER_BETA))
    return float(DEFAULT_CONTROLLER_INPUT_FILTER_BETA)


def default_input_filter_gamma_for_controller(controller_type: str) -> float:
    """Return default input filter gamma gain for a controller token."""

    token = str(controller_type or DEFAULT_CONTROLLER_TYPE).strip().upper()
    if token in CONTROLLER_TYPE_DEFAULTS:
        return float(CONTROLLER_TYPE_DEFAULTS[token].get("input_filter_gamma", DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA))
    return float(DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)


def default_sampling_rate_for_controller(controller_type: str) -> float:
    """Return default control loop rate for a controller token."""

    token = str(controller_type or DEFAULT_CONTROLLER_TYPE).strip().upper()
    if token in CONTROLLER_TYPE_DEFAULTS:
        return float(CONTROLLER_TYPE_DEFAULTS[token]["sampling_rate_hz"])
    return float(DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)


def optimization_preferences_defaults() -> dict[str, object]:
    """Return canonical defaults for optimization UI/headless preference fields."""

    method_items = [
        str(canonical_input_filter_method(v))
        for v in list(CONTROLLER_INPUT_FILTER_METHOD_ITEMS)
    ]
    material_options = [str(v) for v in list(OBJECT_MATERIAL_PRESET_OPTIONS)]
    return {
        "optimization_sensor_groups_text": "",
        "optimization_link_selected_tips": bool(DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS),
        "optimization_sensor_families_text": str(DEFAULT_OPTIMIZATION_SENSOR_FAMILIES_TEXT),
        "optimization_scenarios_text": "",
        "optimization_pop_size": int(DEFAULT_OPTIMIZATION_POPULATION_SIZE),
        "optimization_parallel_workers": int(DEFAULT_OPTIMIZATION_PARALLEL_WORKERS),
        "optimization_generations": int(DEFAULT_OPTIMIZATION_GENERATIONS),
        "optimization_eval_duration_s": float(DEFAULT_OPTIMIZATION_EVAL_DURATION_S),
        "optimization_mutation_std_ratio": float(DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO),
        "optimization_elite_count": int(DEFAULT_OPTIMIZATION_ELITE_COUNT),
        "optimization_young_min": float(OPT_YOUNG_MIN),
        "optimization_young_max": float(OPT_YOUNG_MAX),
        "optimization_damping_min": float(OPT_DAMPING_MIN),
        "optimization_damping_max": float(OPT_DAMPING_MAX),
        "optimization_poisson_min": float(OPT_POISSON_MIN),
        "optimization_poisson_max": float(OPT_POISSON_MAX),
        "optimization_coevolve_material": bool(DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL),
        "optimization_material_mode": str(DEFAULT_OPTIMIZATION_MATERIAL_MODE),
        "optimization_material_backend_body_type": str(sensor_defaults.DEFAULT_TIP_BODY_TYPE),
        "optimization_material_presets_text": str(DEFAULT_OPTIMIZATION_MATERIAL_PRESETS),
        "optimization_object_material_presets_text": ", ".join(material_options),
        "optimization_material_fixed_family": str(DEFAULT_OPTIMIZATION_MATERIAL_FIXED_FAMILY),
        "optimization_material_fixed_young": float(OPT_YOUNG_MIN),
        "optimization_material_fixed_damping": float(OPT_DAMPING_MIN),
        "optimization_material_fixed_poisson": float(OPT_POISSON_MIN),
        "optimization_coevolve_controller": bool(DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER),
        "optimization_controller_genes_text": str(DEFAULT_OPTIMIZATION_CONTROLLER_GENES_TEXT),
        "optimization_use_current_values_for_fixed": True,
        "optimization_controller_types_text": str(DEFAULT_OPTIMIZATION_CONTROLLER_TYPES),
        "optimization_input_filter_methods_text": ", ".join(method_items),
        "optimization_pid_kp_min": float(DEFAULT_OPTIMIZATION_PID_KP_MIN),
        "optimization_pid_kp_max": float(DEFAULT_OPTIMIZATION_PID_KP_MAX),
        "optimization_pid_ki_min": float(DEFAULT_OPTIMIZATION_PID_KI_MIN),
        "optimization_pid_ki_max": float(DEFAULT_OPTIMIZATION_PID_KI_MAX),
        "optimization_pid_kd_min": float(DEFAULT_OPTIMIZATION_PID_KD_MIN),
        "optimization_pid_kd_max": float(DEFAULT_OPTIMIZATION_PID_KD_MAX),
        "optimization_mpc_q_min": float(DEFAULT_OPTIMIZATION_MPC_Q_MIN),
        "optimization_mpc_q_max": float(DEFAULT_OPTIMIZATION_MPC_Q_MAX),
        "optimization_mpc_r_min": float(DEFAULT_OPTIMIZATION_MPC_R_MIN),
        "optimization_mpc_r_max": float(DEFAULT_OPTIMIZATION_MPC_R_MAX),
        "optimization_mpc_lf_min": float(DEFAULT_OPTIMIZATION_MPC_LF_MIN),
        "optimization_mpc_lf_max": float(DEFAULT_OPTIMIZATION_MPC_LF_MAX),
        "optimization_mpc_ld_min": float(DEFAULT_OPTIMIZATION_MPC_LD_MIN),
        "optimization_mpc_ld_max": float(DEFAULT_OPTIMIZATION_MPC_LD_MAX),
        "optimization_mpc_horizon_min": int(DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN),
        "optimization_mpc_horizon_max": int(DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX),
        "optimization_ctrl_rate_min_hz": float(DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ),
        "optimization_ctrl_rate_max_hz": float(DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ),
        "optimization_pre_contact_velocity_scale_min": float(DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN),
        "optimization_pre_contact_velocity_scale_max": float(DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX),
        "optimization_input_alpha_min": float(DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN),
        "optimization_input_alpha_max": float(DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX),
        "optimization_input_beta_min": float(DEFAULT_OPTIMIZATION_INPUT_BETA_MIN),
        "optimization_input_beta_max": float(DEFAULT_OPTIMIZATION_INPUT_BETA_MAX),
        "optimization_input_gamma_min": float(DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN),
        "optimization_input_gamma_max": float(DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX),
        "optimization_result_name": "",
        "optimization_run_headless": False,
        "optimization_evolution_use_moving_average": False,
        "optimization_star_history_count": int(DEFAULT_OPTIMIZATION_STAR_HISTORY_COUNT),
        "optimization_sensor_model_strict_mode": True,
        "optimization_runtime_speed_scale": float(DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE),
        "optimization_fidelity_profile": str(DEFAULT_OPTIMIZATION_FIDELITY_PROFILE),
        "optimization_use_noisy_measurement": bool(DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT),
        "optimization_algorithm": str(DEFAULT_OPTIMIZATION_ALGORITHM),
        "optimization_cma_step_scale": float(DEFAULT_OPTIMIZATION_CMA_STEP_SCALE),
        "optimization_cma_mean_lr": float(DEFAULT_OPTIMIZATION_CMA_MEAN_LR),
        "optimization_cma_cov_lr": float(DEFAULT_OPTIMIZATION_CMA_COV_LR),
        "optimization_cma_elite_frac": float(DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC),
        "optimization_cma_cov_reg": float(DEFAULT_OPTIMIZATION_CMA_COV_REG),
        "optimization_cma_category_mutation_prob": float(DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB),
        "optimization_fitness_error_weight": float(DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT),
        "optimization_fitness_ideal_input_similarity_weight": float(
            DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT
        ),
        "optimization_fitness_overshoot_weight": float(DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT),
        "optimization_fitness_stability_weight": float(DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT),
        "optimization_fitness_command_effort_weight": float(
            DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT
        ),
        "optimization_fitness_controller_compute_weight": float(
            DEFAULT_OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT
        ),
        "optimization_fitness_noise_quality_weight": float(
            DEFAULT_OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT
        ),
        "optimization_fitness_warmup_skip_s": float(DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S),
        "optimization_seed": int(DEFAULT_OPTIMIZATION_SEED),
    }


def export_defaults() -> dict[str, object]:
    """Return a deep-copied snapshot of grouped UI/runtime defaults."""

    return {name: deepcopy(values) for name, values in DEFAULTS_SECTIONS.items()}

"""Optimization-local constants and utility functions.

Role in runtime architecture:
    Single source of optimization-relevant defaults, bounds, and canonicalization
    functions. Replaces lazy imports from ``ui.runtime.shared.defaults`` so the
    optimization package has no direct UI dependency.
Key collaborators:
    - ``robot_grasp.robotics.control.defaults`` (controller catalog)
    - ``robot_grasp.robotics.sensing.defaults`` (sensing constants)
Invariants and safety constraints:
    - Values MUST stay in sync with ``ui.runtime.shared.constants``.
    - No imports from ``robot_grasp.ui`` are allowed in this module.
"""

import robot_grasp.robotics.control.defaults as control_defaults
import robot_grasp.robotics.sensing.defaults as sensor_defaults
from robot_grasp.config.scenarios import models as scenario_models
from robot_grasp.robotics.sensing.costs import (
    DEFAULT_NOISE_QUALITY_PRESET,
    NOISE_QUALITY_PRESET_OPTIONS,
)
from robot_grasp.simulator import object_xml_library as object_defaults

# ---------------------------------------------------------------------------
# Generic runtime
# ---------------------------------------------------------------------------
DEFAULT_SCENARIO_ID = scenario_models.DEFAULT_SCENARIO_ID
DEFAULT_SCENARIO_END_TIME_S = scenario_models.DEFAULT_SCENARIO_END_TIME_S
SCENARIO_END_TIME_MIN_S = scenario_models.SCENARIO_END_TIME_MIN_S
SCENARIO_END_TIME_MAX_S = scenario_models.SCENARIO_END_TIME_MAX_S

# ---------------------------------------------------------------------------
# Controller mode / type  (pass-through from control catalog)
# ---------------------------------------------------------------------------
DEFAULT_CONTROLLER_TYPE = control_defaults.DEFAULT_CONTROLLER_TYPE

# ---------------------------------------------------------------------------
# Main command defaults
# ---------------------------------------------------------------------------
DEFAULT_TARGET_FORCE = control_defaults.DEFAULT_TARGET_FORCE

# ---------------------------------------------------------------------------
# Input filter defaults
# ---------------------------------------------------------------------------
DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED = control_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED
CONTROLLER_INPUT_FILTER_METHOD_ITEMS = control_defaults.CONTROLLER_INPUT_FILTER_METHOD_ITEMS
CONTROLLER_INPUT_FILTER_METHODS = control_defaults.CONTROLLER_INPUT_FILTER_METHODS
DEFAULT_CONTROLLER_INPUT_FILTER_METHOD = control_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD
DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD = control_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD = control_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD
DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA = control_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA = control_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA
DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA = control_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA
CONTROLLER_INPUT_FILTER_ALPHA_MIN = control_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN
CONTROLLER_INPUT_FILTER_ALPHA_MAX = control_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX
DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA = control_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA = control_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA
DEFAULT_CONTROLLER_INPUT_FILTER_BETA = control_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA
CONTROLLER_INPUT_FILTER_BETA_MIN = control_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN
CONTROLLER_INPUT_FILTER_BETA_MAX = control_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX
DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA = control_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA = control_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA
DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA = control_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA
CONTROLLER_INPUT_FILTER_GAMMA_MIN = control_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN
CONTROLLER_INPUT_FILTER_GAMMA_MAX = control_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX
DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ = control_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ
DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ = control_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ
DEFAULT_CONTROLLER_SAMPLING_RATE_HZ = control_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ
CONTROLLER_SAMPLING_RATE_MIN_HZ = control_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ
CONTROLLER_SAMPLING_RATE_MAX_HZ = control_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ

# ---------------------------------------------------------------------------
# PID defaults and bounds  (pass-through from control catalog)
# ---------------------------------------------------------------------------
DEFAULT_PID_KP = control_defaults.DEFAULT_PID_KP
DEFAULT_PID_KI = control_defaults.DEFAULT_PID_KI
DEFAULT_PID_KD = control_defaults.DEFAULT_PID_KD
DEFAULT_PID_KP_MIN = control_defaults.DEFAULT_PID_KP_MIN
DEFAULT_PID_KP_MAX = control_defaults.DEFAULT_PID_KP_MAX
DEFAULT_PID_KI_MIN = control_defaults.DEFAULT_PID_KI_MIN
DEFAULT_PID_KI_MAX = control_defaults.DEFAULT_PID_KI_MAX
DEFAULT_PID_KD_MIN = control_defaults.DEFAULT_PID_KD_MIN
DEFAULT_PID_KD_MAX = control_defaults.DEFAULT_PID_KD_MAX

# ---------------------------------------------------------------------------
# MPC defaults and bounds  (pass-through from control catalog)
# ---------------------------------------------------------------------------
DEFAULT_MPC_Q = control_defaults.DEFAULT_MPC_Q
DEFAULT_MPC_R = control_defaults.DEFAULT_MPC_R
MPC_Q_MIN = control_defaults.MPC_Q_MIN
MPC_Q_MAX = control_defaults.MPC_Q_MAX
MPC_R_MIN = control_defaults.MPC_R_MIN
MPC_R_MAX = control_defaults.MPC_R_MAX
DEFAULT_MPC_LF = control_defaults.DEFAULT_MPC_LF
DEFAULT_MPC_LD = control_defaults.DEFAULT_MPC_LD
DEFAULT_MPC_HORIZON = control_defaults.DEFAULT_MPC_HORIZON
MPC_LF_MIN = control_defaults.MPC_LF_MIN
MPC_LF_MAX = control_defaults.MPC_LF_MAX
MPC_LD_MIN = control_defaults.MPC_LD_MIN
MPC_LD_MAX = control_defaults.MPC_LD_MAX
MPC_HORIZON_MIN = control_defaults.MPC_HORIZON_MIN
MPC_HORIZON_MAX = control_defaults.MPC_HORIZON_MAX

# ---------------------------------------------------------------------------
# Generic controller bounds
# ---------------------------------------------------------------------------
DEFAULT_OUT_LIMIT = control_defaults.DEFAULT_OUT_LIMIT
DEFAULT_MAX_VEL = control_defaults.DEFAULT_MAX_VEL
DEFAULT_PRE_CONTACT_VELOCITY_SCALE = control_defaults.FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE
PRE_CONTACT_VELOCITY_SCALE_MIN = control_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN
PRE_CONTACT_VELOCITY_SCALE_MAX = control_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX

# ---------------------------------------------------------------------------
# Topology defaults
# ---------------------------------------------------------------------------
DEFAULT_TOPOLOGY_PROX_WEIGHT = control_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT
DEFAULT_TOPOLOGY_DIST_WEIGHT = control_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT
DEFAULT_TOPOLOGY_BALANCE_GAIN = control_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN
DEFAULT_TOPOLOGY_CROSS_COUPLING = control_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING

# ---------------------------------------------------------------------------
# Sensor model
# ---------------------------------------------------------------------------
DEFAULT_SENSOR_MODEL_STRICT_MODE = sensor_defaults.DEFAULT_SENSOR_MODEL_STRICT_MODE

# ---------------------------------------------------------------------------
# Material search-space bounds
# ---------------------------------------------------------------------------
OPT_YOUNG_MIN = 1e3
OPT_YOUNG_MAX = 2e5
OPT_DAMPING_MIN = 0.0
OPT_DAMPING_MAX = 0.35
OPT_POISSON_MIN = 0.0
OPT_POISSON_MAX = 0.49

# ---------------------------------------------------------------------------
# Object material presets
# ---------------------------------------------------------------------------
OBJECT_MATERIAL_PRESET_BALANCED = object_defaults.OBJECT_MATERIAL_PRESET_BALANCED
OBJECT_MATERIAL_PRESET_GRIPPY_SOFT = object_defaults.OBJECT_MATERIAL_PRESET_GRIPPY_SOFT
OBJECT_MATERIAL_PRESET_SLIPPERY_HARD = object_defaults.OBJECT_MATERIAL_PRESET_SLIPPERY_HARD
OBJECT_MATERIAL_PRESET_HUMAN_TOUCH = object_defaults.OBJECT_MATERIAL_PRESET_HUMAN_TOUCH
OBJECT_MATERIAL_PRESET_OPTIONS = object_defaults.OBJECT_MATERIAL_PRESET_OPTIONS
DEFAULT_OBJECT_MATERIAL_PRESET = object_defaults.DEFAULT_OBJECT_MATERIAL_PRESET

# ---------------------------------------------------------------------------
# Optimization-specific defaults and search bounds
# ---------------------------------------------------------------------------
OPTIMIZATION_HISTORY_MAX_POINTS = 500
DEFAULT_OPTIMIZATION_POPULATION_SIZE = 16
DEFAULT_OPTIMIZATION_PARALLEL_WORKERS = 8
DEFAULT_OPTIMIZATION_GENERATIONS = 40
DEFAULT_OPTIMIZATION_EVAL_DURATION_S = 2.0
DEFAULT_OPTIMIZATION_TARGET_FORCE = 1.5
DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO = 0.15
DEFAULT_OPTIMIZATION_ELITE_COUNT = 2
OPTIMIZATION_POPULATION_SIZE_MIN = 2
OPTIMIZATION_POPULATION_SIZE_MAX = 128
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
OPTIMIZATION_EVAL_POLL_SLEEP_BASE_S = 0.05
OPTIMIZATION_EVAL_POLL_SLEEP_FLOOR_S = 5e-4
OPTIMIZATION_SEGMENT_WALL_TIMEOUT_SAFETY_FACTOR = 25.0
OPTIMIZATION_SEGMENT_WALL_TIMEOUT_FLOOR_S = 0.4
DEFAULT_OPTIMIZATION_RENDER_DECOUPLE = True
DEFAULT_OPTIMIZATION_RENDER_MAX_FPS = 20.0
OPTIMIZATION_RENDER_MAX_FPS_MIN = 1.0
OPTIMIZATION_RENDER_MAX_FPS_MAX = 120.0
DEFAULT_OPTIMIZATION_CAPTURE_FRAMES = True
DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT = True
DEFAULT_OPTIMIZATION_ALGORITHM = "cmaes"
OPTIMIZATION_ALGORITHM_ITEMS = ("ga", "cmaes")
OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_SEPARATE = "separate_population"
OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_GENE = "genome"
OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_ITEMS = (
    OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_SEPARATE,
    OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_GENE,
)
DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE = OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_SEPARATE
# Legacy persisted tokens migrated on load (no two-way back-compat shim).
_OPTIMIZATION_ALGORITHM_LEGACY_ALIASES = {
    "cmaes_cov": "cmaes",
    "cma-es": "cmaes",
    "cma_es": "cmaes",
    "ga_elite": "ga",
    "genetic": "ga",
    "evolutionary": "ga",
}

DEFAULT_OPTIMIZATION_CMA_STEP_SCALE = 1.0
OPTIMIZATION_CMA_STEP_SCALE_MIN = 0.05
OPTIMIZATION_CMA_STEP_SCALE_MAX = 3.0
DEFAULT_OPTIMIZATION_CMA_MEAN_LR = 0.65
OPTIMIZATION_CMA_MEAN_LR_MIN = 0.05
OPTIMIZATION_CMA_MEAN_LR_MAX = 1.0
DEFAULT_OPTIMIZATION_CMA_COV_LR = 0.1
OPTIMIZATION_CMA_COV_LR_MIN = 0.01
OPTIMIZATION_CMA_COV_LR_MAX = 1.0
DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC = 0.45
OPTIMIZATION_CMA_ELITE_FRAC_MIN = 0.05
OPTIMIZATION_CMA_ELITE_FRAC_MAX = 0.9
DEFAULT_OPTIMIZATION_CMA_COV_REG = 1e-5
OPTIMIZATION_CMA_COV_REG_MIN = 1e-8
OPTIMIZATION_CMA_COV_REG_MAX = 1e-2
DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB = 0.3
OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN = 0.0
OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX = 1.0

# Fitness weights
DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT = 1.0
OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT = 0.60
OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT = 0.25
OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MAX = 10.0
DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT = 0.05
OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MAX = 5.0
DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT = 0.0
OPTIMIZATION_FITNESS_COST_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_COST_WEIGHT_MAX = 10.0
# Cost normalisation divisor used when summing manufacturing_cost into the
# fitness penalty.  USD figures are divided by this so the term sits on a
# similar magnitude to the other (unitless) terms before its weight applies.
DEFAULT_OPTIMIZATION_FITNESS_MANUFACTURING_COST_NORMALIZER_USD = 100.0
DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S = 0.05
OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MIN = 0.0
OPTIMIZATION_FITNESS_WARMUP_SKIP_S_MAX = 5.0

# Controller co-evolution ranges
DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER = True
DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL = True
DEFAULT_OPTIMIZATION_MATERIAL_MODE = "continuous"
DEFAULT_OPTIMIZATION_MATERIAL_RANGE_SCOPE = "general"
DEFAULT_OPTIMIZATION_MATERIAL_PRESETS = ", ".join(str(profile) for profile in sensor_defaults.TIP_MATERIAL_PROFILE_OPTIONS)
DEFAULT_OPTIMIZATION_MATERIAL_PRESET_SCOPE = "general"
DEFAULT_OPTIMIZATION_MATERIAL_FAMILY_PRESETS_JSON = "{}"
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

CONTROLLER_TYPE_DEFAULTS = control_defaults.CONTROLLER_TYPE_DEFAULTS


# ---------------------------------------------------------------------------
# Utility / canonicalization functions
# ---------------------------------------------------------------------------


def canonical_input_filter_method(method_name):
    """Return canonical controller input filter method token."""
    token = str(method_name or DEFAULT_CONTROLLER_INPUT_FILTER_METHOD).strip().lower()
    if token in {"ema", "lpf"}:
        return "lpf"
    if token in {"abg", "alpha_beta_gamma"}:
        return "abg"
    if token in {"robust_lpf"}:
        return "robust_lpf"
    if token in CONTROLLER_INPUT_FILTER_METHODS:
        return token
    return DEFAULT_CONTROLLER_INPUT_FILTER_METHOD


def canonical_optimization_algorithm(algorithm_name):
    """Return canonical optimisation algorithm token (``cmaes`` or ``ga``).

    Migrates legacy persisted tokens (``cmaes_cov``, ``ga_elite``, etc.) on
    load.  Unknown values fall back to ``DEFAULT_OPTIMIZATION_ALGORITHM`` so
    a corrupt preference file never crashes the optimisation start path.
    """

    token = str(algorithm_name or "").strip().lower()
    if not token:
        return DEFAULT_OPTIMIZATION_ALGORITHM
    if token in OPTIMIZATION_ALGORITHM_ITEMS:
        return token
    aliased = _OPTIMIZATION_ALGORITHM_LEGACY_ALIASES.get(token)
    if aliased is not None:
        return aliased
    return DEFAULT_OPTIMIZATION_ALGORITHM


def canonical_sensor_family_evolution_mode(mode_name):
    """Return canonical sensor-family evolution mode token."""

    token = str(mode_name or "").strip().lower()
    if token in OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE_ITEMS:
        return token
    return DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE


def canonical_object_material_preset(preset_name):
    """Return canonical object material preset name."""
    raw = str(preset_name or "").strip().lower()
    if raw in {"", "balanced"}:
        return DEFAULT_OBJECT_MATERIAL_PRESET
    if raw in {"grippy_soft"}:
        return OBJECT_MATERIAL_PRESET_GRIPPY_SOFT
    if raw in {"slippery_hard"}:
        return OBJECT_MATERIAL_PRESET_SLIPPERY_HARD
    if raw in {"human_touch"}:
        return OBJECT_MATERIAL_PRESET_HUMAN_TOUCH
    if raw in set(OBJECT_MATERIAL_PRESET_OPTIONS):
        return raw
    return DEFAULT_OBJECT_MATERIAL_PRESET


def object_material_continuous_from_preset(preset_name):
    """Return continuous material parameters anchored to a preset name."""
    canonical = canonical_object_material_preset(preset_name)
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


def optimization_preferences_defaults():
    """Return canonical defaults for optimization preference fields."""
    method_items = [
        str(canonical_input_filter_method(v))
        for v in list(CONTROLLER_INPUT_FILTER_METHOD_ITEMS)
    ]
    material_options = [str(v) for v in list(OBJECT_MATERIAL_PRESET_OPTIONS)]
    return {
        "optimization_sensor_groups_text": "",
        "optimization_link_selected_tips": bool(DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS),
        "optimization_sensor_families_text": str(DEFAULT_OPTIMIZATION_SENSOR_FAMILIES_TEXT),
        "optimization_sensor_family_evolution_mode": str(DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE),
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
        "optimization_material_range_scope": str(DEFAULT_OPTIMIZATION_MATERIAL_RANGE_SCOPE),
        "optimization_material_family_ranges_json": "{}",
        "optimization_material_backend_body_type": str(sensor_defaults.DEFAULT_TIP_BODY_TYPE),
        "optimization_material_presets_text": str(DEFAULT_OPTIMIZATION_MATERIAL_PRESETS),
        "optimization_material_preset_scope": str(DEFAULT_OPTIMIZATION_MATERIAL_PRESET_SCOPE),
        "optimization_material_family_presets_json": str(DEFAULT_OPTIMIZATION_MATERIAL_FAMILY_PRESETS_JSON),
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
        "optimization_sensor_model_strict_mode": True,
        "optimization_runtime_speed_scale": float(DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE),
        "optimization_use_noisy_measurement": bool(DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT),
        "optimization_algorithm": str(DEFAULT_OPTIMIZATION_ALGORITHM),
        "optimization_cma_step_scale": float(DEFAULT_OPTIMIZATION_CMA_STEP_SCALE),
        "optimization_cma_mean_lr": float(DEFAULT_OPTIMIZATION_CMA_MEAN_LR),
        "optimization_cma_cov_lr": float(DEFAULT_OPTIMIZATION_CMA_COV_LR),
        "optimization_cma_elite_frac": float(DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC),
        "optimization_cma_cov_reg": float(DEFAULT_OPTIMIZATION_CMA_COV_REG),
        "optimization_cma_category_mutation_prob": float(DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB),
        "optimization_fitness_tracking_weight": float(DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT),
        "optimization_fitness_overshoot_weight": float(DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT),
        "optimization_fitness_smoothness_weight": float(DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT),
        "optimization_fitness_effort_weight": float(DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT),
        "optimization_fitness_cost_weight": float(DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT),
        "optimization_fitness_grid_enabled": False,
        "optimization_fitness_tracking_min": float(DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT),
        "optimization_fitness_tracking_max": float(DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT),
        "optimization_fitness_tracking_samples": 1,
        "optimization_fitness_overshoot_min": float(DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT),
        "optimization_fitness_overshoot_max": float(DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT),
        "optimization_fitness_overshoot_samples": 1,
        "optimization_fitness_smoothness_min": float(DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT),
        "optimization_fitness_smoothness_max": float(DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT),
        "optimization_fitness_smoothness_samples": 1,
        "optimization_fitness_effort_min": float(DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT),
        "optimization_fitness_effort_max": float(DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT),
        "optimization_fitness_effort_samples": 1,
        "optimization_fitness_cost_min": float(DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT),
        "optimization_fitness_cost_max": float(DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT),
        "optimization_fitness_cost_samples": 1,
        "optimization_noise_quality_preset": str(DEFAULT_NOISE_QUALITY_PRESET),
        "optimization_noise_quality_presets_text": ", ".join(NOISE_QUALITY_PRESET_OPTIONS),
        "optimization_coevolve_noise_quality_preset": False,
        "optimization_fitness_warmup_skip_s": float(DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S),
        "optimization_seed": int(DEFAULT_OPTIMIZATION_SEED),
    }

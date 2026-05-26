"""Facade re-export for UI/runtime shared defaults, constants, and conversions.

Role in runtime architecture:
    Thin re-export layer that preserves the original ``defaults`` import
    surface while delegating pure constants to ``constants`` and
    control-related conversions to ``robotics.control.defaults``.
Key collaborators:
    - ``robot_grasp.ui.runtime.shared.constants`` (pure data)
    - ``robot_grasp.robotics.control.defaults`` (control conversions)
    - ``robot_grasp.robotics.sensing.defaults`` (sensing pass-through)
Invariants and safety constraints:
    - Every public name previously available from this module MUST remain
      importable from here to avoid breaking downstream consumers.
    - Preserve lock-safe SharedState access boundaries between UI and physics
      threads.
"""

from copy import deepcopy

import robot_grasp.robotics.control.defaults as control_defaults
import robot_grasp.robotics.sensing.defaults as sensor_defaults
from robot_grasp.simulator import object_xml_library as _object_xml_library

from .constants import *  # noqa: F401,F403

# Re-export control conversion functions that were moved to control.defaults.
from robot_grasp.robotics.control.defaults import (  # noqa: F401
    canonical_force_command_mode,
    mpc_q_from_log10,
    mpc_q_to_log10,
    mpc_r_from_log10,
    mpc_r_to_log10,
)

# Re-export noise-quality preset metadata so dashboard code can reach it
# through ``ui_defaults`` without importing the sensing.costs module directly.
from robot_grasp.robotics.sensing.costs import (  # noqa: F401
    DEFAULT_NOISE_QUALITY_PRESET,
    NOISE_QUALITY_PRESET_OPTIONS,
    canonical_noise_quality_preset,
)

DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT = ", ".join(NOISE_QUALITY_PRESET_OPTIONS)

# Import names from constants for local use in functions below.
from .constants import (
    CONTROLLER_INPUT_FILTER_METHOD_ITEMS,
    CONTROLLER_INPUT_FILTER_METHODS,
    CONTROLLER_TYPE_DEFAULTS,
    DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA,
    DEFAULT_CONTROLLER_INPUT_FILTER_BETA,
    DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA,
    DEFAULT_CONTROLLER_INPUT_FILTER_METHOD,
    DEFAULT_CONTROLLER_SAMPLING_RATE_HZ,
    DEFAULT_CONTROLLER_TYPE,
    DEFAULT_FORCE_COMMAND_MODE,
    DEFAULT_MPC_Q,
    DEFAULT_MPC_R,
    DEFAULT_OBJECT_MATERIAL_PRESET,
    DEFAULT_OPTIMIZATION_ALGORITHM,
    DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB,
    DEFAULT_OPTIMIZATION_CMA_COV_LR,
    DEFAULT_OPTIMIZATION_CMA_COV_REG,
    DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC,
    DEFAULT_OPTIMIZATION_CMA_MEAN_LR,
    DEFAULT_OPTIMIZATION_CMA_STEP_SCALE,
    DEFAULT_OPTIMIZATION_CONTROLLER_GENES_TEXT,
    DEFAULT_OPTIMIZATION_CONTROLLER_TYPES,
    DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER,
    DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL,
    DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ,
    DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ,
    DEFAULT_OPTIMIZATION_ELITE_COUNT,
    DEFAULT_OPTIMIZATION_EVAL_DURATION_S,
    DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT,
    DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT,
    DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT,
    DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT,
    DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT,
    DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S,
    DEFAULT_OPTIMIZATION_FIXED_SENSOR_FAMILY,
    DEFAULT_OPTIMIZATION_GENERATIONS,
    DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX,
    DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN,
    DEFAULT_OPTIMIZATION_INPUT_BETA_MAX,
    DEFAULT_OPTIMIZATION_INPUT_BETA_MIN,
    DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX,
    DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN,
    DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS,
    DEFAULT_OPTIMIZATION_MATERIAL_FAMILY_PRESETS_JSON,
    DEFAULT_OPTIMIZATION_MATERIAL_FIXED_FAMILY,
    DEFAULT_OPTIMIZATION_MATERIAL_MODE,
    DEFAULT_OPTIMIZATION_MATERIAL_PRESET_SCOPE,
    DEFAULT_OPTIMIZATION_MATERIAL_PRESETS,
    DEFAULT_OPTIMIZATION_MATERIAL_RANGE_SCOPE,
    DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX,
    DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN,
    DEFAULT_OPTIMIZATION_MPC_LD_MAX,
    DEFAULT_OPTIMIZATION_MPC_LD_MIN,
    DEFAULT_OPTIMIZATION_MPC_LF_MAX,
    DEFAULT_OPTIMIZATION_MPC_LF_MIN,
    DEFAULT_OPTIMIZATION_MPC_Q_MAX,
    DEFAULT_OPTIMIZATION_MPC_Q_MIN,
    DEFAULT_OPTIMIZATION_MPC_R_MAX,
    DEFAULT_OPTIMIZATION_MPC_R_MIN,
    DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO,
    DEFAULT_OPTIMIZATION_PARALLEL_WORKERS,
    DEFAULT_OPTIMIZATION_PID_KD_MAX,
    DEFAULT_OPTIMIZATION_PID_KD_MIN,
    DEFAULT_OPTIMIZATION_PID_KI_MAX,
    DEFAULT_OPTIMIZATION_PID_KI_MIN,
    DEFAULT_OPTIMIZATION_PID_KP_MAX,
    DEFAULT_OPTIMIZATION_PID_KP_MIN,
    DEFAULT_OPTIMIZATION_POPULATION_SIZE,
    DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX,
    DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN,
    DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE,
    DEFAULT_OPTIMIZATION_SEED,
    DEFAULT_OPTIMIZATION_SENSOR_FAMILIES_TEXT,
    DEFAULT_OPTIMIZATION_SENSOR_FAMILY_EVOLUTION_MODE,
    DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT,
    DEFAULTS_SECTIONS,
    FORCE_COMMAND_MODES,
    MPC_Q_LOG10_MAX,
    MPC_Q_LOG10_MIN,
    MPC_Q_MAX,
    MPC_Q_MIN,
    MPC_R_LOG10_MAX,
    MPC_R_LOG10_MIN,
    MPC_R_MAX,
    MPC_R_MIN,
    OBJECT_MATERIAL_PRESET_BALANCED,
    OBJECT_MATERIAL_PRESET_GRIPPY_SOFT,
    OBJECT_MATERIAL_PRESET_HUMAN_TOUCH,
    OBJECT_MATERIAL_PRESET_OPTIONS,
    OBJECT_MATERIAL_PRESET_PARAMS,
    OBJECT_MATERIAL_PRESET_SLIPPERY_HARD,
    OPT_DAMPING_MAX,
    OPT_DAMPING_MIN,
    OPT_POISSON_MAX,
    OPT_POISSON_MIN,
    OPT_YOUNG_MAX,
    OPT_YOUNG_MIN,
)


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


def object_material_preset_params(preset_name):
    """Return MuJoCo contact params for a named object material preset."""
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
    """Return continuous material parameters anchored to a preset name."""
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


def default_input_filter_alpha_for_controller(controller_type: str) -> float:
    """Return default input filter alpha for a controller token."""

    token = str(controller_type or DEFAULT_CONTROLLER_TYPE).strip().upper()
    if token in CONTROLLER_TYPE_DEFAULTS:
        return float(CONTROLLER_TYPE_DEFAULTS[token]["input_filter_alpha"])
    return float(DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)


def clamp_scenario_target_force(target_force: float, max_force_n: float) -> float:
    """Clamp scenario target force using explicit signed runtime semantics."""

    force_limit = float(max(0.0, abs(float(max_force_n))))
    target = float(target_force)
    return float(max(-force_limit, min(force_limit, target)))


def canonical_input_filter_method(method_name: str) -> str:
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
        "optimization_noise_quality_presets_text": str(DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT),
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
        "optimization_fitness_warmup_skip_s": float(DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S),
        "optimization_seed": int(DEFAULT_OPTIMIZATION_SEED),
    }


def export_defaults() -> dict[str, object]:
    """Return a deep-copied snapshot of grouped UI/runtime defaults."""

    return {name: deepcopy(values) for name, values in DEFAULTS_SECTIONS.items()}


def canonical_object_shape(name) -> str:
    """Return canonical grasped-object shape token with safe fallback."""

    return _object_xml_library.canonical_object_shape(name)


def canonical_object_size_preset(name) -> str:
    """Return canonical grasped-object size preset token with safe fallback."""

    return _object_xml_library.canonical_object_size_preset(name)


def canonical_object_mass_kg(value) -> float:
    """Return clamped grasped-object mass in kilograms with safe fallback."""

    return _object_xml_library.canonical_object_mass_kg(value)


def canonical_object_mesh(name) -> str:
    """Return canonical mesh filename with safe fallback to first available."""

    return _object_xml_library.canonical_object_mesh(name)


def object_config_from_state(state) -> dict[str, object]:
    """Return object_config dict consumed by inject_modeled_object."""

    shape = canonical_object_shape(getattr(state, "grasped_object_shape", None))
    size_preset = canonical_object_size_preset(getattr(state, "grasped_object_size_preset", None))
    mass_kg = canonical_object_mass_kg(getattr(state, "grasped_object_mass_kg", None))
    mesh = canonical_object_mesh(getattr(state, "grasped_object_mesh", None))
    return {
        "shape": shape,
        "size_preset": size_preset,
        "mass_kg": float(mass_kg),
        "mesh_filename": mesh,
    }

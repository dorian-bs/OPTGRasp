"""Runtime module for robot_grasp.optimization.variables.registry.

Role in runtime architecture:
    Orchestrates optimization variables, scoring, and batch evaluation workflows.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from dataclasses import dataclass


def _ui_defaults():
    import robot_grasp.ui.runtime.shared.defaults as ui_defaults

    return ui_defaults


@dataclass(frozen=True)
class ControllerGeneSpec:
    """Implement ControllerGeneSpec behavior."""
    key: str
    label: str
    value_type: str
CONTROLLER_GENE_ORDER = (
    "controller_type",
    "pid_kp",
    "pid_ki",
    "pid_kd",
    "mpc_q",
    "mpc_r",
    "mpc_lf",
    "mpc_ld",
    "mpc_horizon",
    "pre_contact_velocity_scale",
    "controller_sampling_rate_hz",
    "controller_input_filter_method",
    "controller_input_filter_alpha",
    "controller_input_filter_beta",
    "controller_input_filter_gamma",
)

CONTROLLER_GENE_LABELS = {
    "controller_type": "Controller Type",
    "pid_kp": "PID Kp",
    "pid_ki": "PID Ki",
    "pid_kd": "PID Kd",
    "mpc_q": "MPC Q",
    "mpc_r": "MPC R",
    "mpc_lf": "MPC L_f",
    "mpc_ld": "MPC L_d",
    "mpc_horizon": "MPC Horizon",
    "pre_contact_velocity_scale": "Pre-Contact Closing Scale",
    "controller_sampling_rate_hz": "Sampling Freq (Hz)",
    "controller_input_filter_method": "Input Filter Method",
    "controller_input_filter_alpha": "Input Alpha",
    "controller_input_filter_beta": "Input Beta",
    "controller_input_filter_gamma": "Input Gamma",
}

CONTROLLER_NUMERIC_GENES = (
    "pid_kp",
    "pid_ki",
    "pid_kd",
    "mpc_q",
    "mpc_r",
    "mpc_lf",
    "mpc_ld",
    "mpc_horizon",
    "pre_contact_velocity_scale",
    "controller_sampling_rate_hz",
    "controller_input_filter_alpha",
    "controller_input_filter_beta",
    "controller_input_filter_gamma",
)

CONTROLLER_INTEGER_GENES = (
    "mpc_horizon",
)


def _controller_gene_specs():
    ui_defaults = _ui_defaults()
    return (
        ControllerGeneSpec("controller_type", CONTROLLER_GENE_LABELS["controller_type"], "categorical"),
        ControllerGeneSpec("pid_kp", CONTROLLER_GENE_LABELS["pid_kp"], "float"),
        ControllerGeneSpec("pid_ki", CONTROLLER_GENE_LABELS["pid_ki"], "float"),
        ControllerGeneSpec("pid_kd", CONTROLLER_GENE_LABELS["pid_kd"], "float"),
        ControllerGeneSpec("mpc_q", CONTROLLER_GENE_LABELS["mpc_q"], "float"),
        ControllerGeneSpec("mpc_r", CONTROLLER_GENE_LABELS["mpc_r"], "float"),
        ControllerGeneSpec("mpc_lf", CONTROLLER_GENE_LABELS["mpc_lf"], "float"),
        ControllerGeneSpec("mpc_ld", CONTROLLER_GENE_LABELS["mpc_ld"], "float"),
        ControllerGeneSpec("mpc_horizon", CONTROLLER_GENE_LABELS["mpc_horizon"], "int"),
        ControllerGeneSpec("pre_contact_velocity_scale", CONTROLLER_GENE_LABELS["pre_contact_velocity_scale"], "float"),
        ControllerGeneSpec("controller_sampling_rate_hz", CONTROLLER_GENE_LABELS["controller_sampling_rate_hz"], "float"),
        ControllerGeneSpec("controller_input_filter_method", CONTROLLER_GENE_LABELS["controller_input_filter_method"], "categorical"),
        ControllerGeneSpec("controller_input_filter_alpha", CONTROLLER_GENE_LABELS["controller_input_filter_alpha"], "float"),
        ControllerGeneSpec("controller_input_filter_beta", CONTROLLER_GENE_LABELS["controller_input_filter_beta"], "float"),
        ControllerGeneSpec("controller_input_filter_gamma", CONTROLLER_GENE_LABELS["controller_input_filter_gamma"], "float"),
    )


def controller_gene_items():
    """Execute controller gene items."""
    return [(key, CONTROLLER_GENE_LABELS[key]) for key in CONTROLLER_GENE_ORDER]


def controller_gene_search_bounds():
    """Execute controller gene search bounds."""
    ui_defaults = _ui_defaults()
    out = {}
    out["pid_kp"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_PID_KP_SEARCH_MAX", 1e6)),
    )
    out["pid_ki"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_PID_KI_SEARCH_MAX", 1e6)),
    )
    out["pid_kd"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_PID_KD_SEARCH_MAX", 1e6)),
    )
    out["mpc_q"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MIN", 1e-8)),
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_Q_SEARCH_MAX", 1e9)),
    )
    out["mpc_r"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MIN", 1e-8)),
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_R_SEARCH_MAX", 1e9)),
    )
    out["mpc_lf"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_LF_SEARCH_MAX", 1e4)),
    )
    out["mpc_ld"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_LD_SEARCH_MAX", 1e3)),
    )
    out["mpc_horizon"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MIN", 1)),
        float(getattr(ui_defaults, "OPTIMIZATION_MPC_HORIZON_SEARCH_MAX", 2000)),
    )
    out["pre_contact_velocity_scale"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MIN", 0.01)),
        float(getattr(ui_defaults, "OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX", 3.0)),
    )
    out["controller_sampling_rate_hz"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MIN_HZ", 0.1)),
        float(getattr(ui_defaults, "OPTIMIZATION_CTRL_RATE_SEARCH_MAX_HZ", 5000.0)),
    )
    out["controller_input_filter_alpha"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_INPUT_ALPHA_SEARCH_MAX", 1.0)),
    )
    out["controller_input_filter_beta"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_INPUT_BETA_SEARCH_MAX", 1.0)),
    )
    out["controller_input_filter_gamma"] = (
        float(getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MIN", 0.0)),
        float(getattr(ui_defaults, "OPTIMIZATION_INPUT_GAMMA_SEARCH_MAX", 1.0)),
    )
    return out


def controller_default_fixed_values():
    """Execute controller default fixed values."""
    ui_defaults = _ui_defaults()
    defaults = {}
    defaults["controller_type"] = str(ui_defaults.DEFAULT_CONTROLLER_TYPE)
    defaults["pid_kp"] = float(ui_defaults.DEFAULT_PID_KP)
    defaults["pid_ki"] = float(ui_defaults.DEFAULT_PID_KI)
    defaults["pid_kd"] = float(ui_defaults.DEFAULT_PID_KD)
    defaults["mpc_q"] = float(ui_defaults.DEFAULT_MPC_Q)
    defaults["mpc_r"] = float(ui_defaults.DEFAULT_MPC_R)
    defaults["mpc_lf"] = float(ui_defaults.DEFAULT_MPC_LF)
    defaults["mpc_ld"] = float(ui_defaults.DEFAULT_MPC_LD)
    defaults["mpc_horizon"] = int(ui_defaults.DEFAULT_MPC_HORIZON)
    defaults["pre_contact_velocity_scale"] = float(ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)
    defaults["controller_sampling_rate_hz"] = float(ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)
    defaults["controller_input_filter_method"] = str(
        ui_defaults.canonical_input_filter_method(
            getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")
        )
    )
    defaults["controller_input_filter_alpha"] = float(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)
    defaults["controller_input_filter_beta"] = float(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))
    defaults["controller_input_filter_gamma"] = float(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))
    return defaults


def normalize_controller_fixed_defaults(raw_data):
    """Execute normalize controller fixed defaults."""
    ui_defaults = _ui_defaults()
    defaults = controller_default_fixed_values()
    if not isinstance(raw_data, dict):
        return defaults

    normalized = dict(defaults)
    for spec in _controller_gene_specs():
        if spec.key not in raw_data:
            continue
        value = raw_data.get(spec.key)
        if spec.value_type == "categorical":
            if spec.key == "controller_input_filter_method":
                normalized[spec.key] = str(ui_defaults.canonical_input_filter_method(value))
            else:
                normalized[spec.key] = str(value)
            continue
        if spec.value_type == "int":
            try:
                normalized[spec.key] = int(value)
            except (TypeError, ValueError):
                pass
            continue
        try:
            normalized[spec.key] = float(value)
        except (TypeError, ValueError):
            pass

    return normalized

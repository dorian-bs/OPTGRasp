"""Runtime module for robot_grasp.robotics.sensing.presets.

Role in runtime architecture:
    Implements tactile sensing models, presets, and helpers used for sim-to-real realism.
Key collaborators:
    - `robot_grasp.robotics.robots.profiles.infer_sensor_layout`
    - `robot_grasp.robotics.sensing.defaults`
Invariants and safety constraints:
    - Keep sensing behavior grounded in calibration-driven model assumptions.
    - Preserve explicit saturation and fallback behavior for modeled and idealized paths.
"""


from __future__ import annotations

from typing import Iterable

from robot_grasp.robotics.robots.profiles import infer_sensor_layout
from . import defaults as sensor_defaults

_SUPPORTED_MODELS = {
    sensor_defaults.DEFAULT_SENSOR_MODEL,
    *sensor_defaults.MODELED_SENSOR_FAMILIES,
}


def _tip_params_for_model(model: str) -> dict[str, object]:
    return {
        "tip_material_profile": sensor_defaults.default_tip_material_profile_for_family(model),
    }


def _base_preset(model: str) -> dict[str, object]:
    cfg: dict[str, object] = dict(
        sensor_defaults.default_sensor_config_entry(
            model,
            include_processor=True,
        )
    )

    if model in _SUPPORTED_MODELS:
        cfg["tip_xml"] = {
            "params": _tip_params_for_model(model),
        }
        cfg["tip_body"] = sensor_defaults.DEFAULT_TIP_BODY_TYPE

    return cfg


def _analytical_defaults() -> dict[str, object]:
    return {
        "stiffness_n_per_m": sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
        "voltage_bias_v": sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V,
        "voltage_gain_v_per_m": sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M,
        "voltage_quadratic_v_per_m2": sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2,
        "min_voltage_v": sensor_defaults.DEFAULT_ANALYTICAL_MIN_VOLTAGE_V,
        "max_voltage_v": sensor_defaults.DEFAULT_ANALYTICAL_MAX_VOLTAGE_V,
        "force_deadzone_n": sensor_defaults.DEFAULT_ANALYTICAL_FORCE_DEADZONE_N,
        "depth_force_consistency_ratio": sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO,
        "depth_force_blend": sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND,
        "depth_dynamics_tau_s": sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S,
    }


def _surrogate_defaults() -> dict[str, object]:
    return {
        "artifact_path": sensor_defaults.DEFAULT_SURROGATE_ARTIFACT_REL_PATH,
        "output_dim": sensor_defaults.DEFAULT_SURROGATE_OUTPUT_DIM,
        "input_scale_xy_m": sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_XY_M,
        "input_scale_depth_m": sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M,
        "output_scale": sensor_defaults.DEFAULT_SURROGATE_OUTPUT_SCALE,
        "scalar_mode": sensor_defaults.DEFAULT_SURROGATE_SCALAR_MODE,
        "force_to_depth_m_per_n": sensor_defaults.DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N,
    }


def _passive_mechanical_defaults() -> dict[str, object]:
    return {
        "young_modulus_pa": sensor_defaults.DEFAULT_P1_YOUNG_MODULUS_PA,
        "contact_frequency_hz": sensor_defaults.DEFAULT_P1_CONTACT_FREQUENCY_HZ,
        "compliance_reference_pa": sensor_defaults.DEFAULT_P1_COMPLIANCE_REFERENCE_PA,
        "hysteresis_loss_fraction": sensor_defaults.DEFAULT_P1_HYSTERESIS_LOSS_FRACTION,
        "saturation_ceiling_n": sensor_defaults.DEFAULT_P1_SATURATION_CEILING_N,
    }


def sensor_preset_for_model(model_name: str, sensor_name: str = "") -> dict[str, object]:
    """Build sensor configuration preset for the specified model family."""
    model = sensor_defaults.canonical_sensor_model_name(model_name)
    if model not in _SUPPORTED_MODELS:
        cfg = dict(
            sensor_defaults.default_sensor_config_entry(
                sensor_defaults.DEFAULT_SENSOR_MODEL,
                include_processor=True,
            )
        )
    else:
        cfg = _base_preset(model)
        if model == "P1":
            cfg["passive_mechanical"] = _passive_mechanical_defaults()
        elif model == "N1":
            cfg["analytical"] = _analytical_defaults()
        elif model == "A2":
            cfg["surrogate"] = _surrogate_defaults()

    if sensor_name:
        cfg["sensor_name"] = str(sensor_name)
    return cfg


def recommended_model_for_sensor(sensor_name: str) -> str:
    """Infer recommended sensor model family from sensor name tokens."""
    lname = str(sensor_name or "").lower()
    if any(tok in lname for tok in ("tactile", "touch", "tip")):
        return sensor_defaults.DEFAULT_TACTILE_SENSOR_MODEL
    return sensor_defaults.DEFAULT_SENSOR_MODEL


def auto_sensor_overrides_for_xml(
    xml_rel_path: str,
    available_sensors: Iterable[str],
    tactile_tokens: Iterable[str] | None = None,
) -> dict[str, dict[str, object]]:
    """Build auto-generated sensor override config for XML scene tactile channels."""
    sensors = [str(s) for s in available_sensors if str(s)]
    layout = infer_sensor_layout(xml_rel_path, sensors)
    tactile = list(layout.tactile_channels)

    if tactile_tokens:
        tokens = [str(t).lower() for t in tactile_tokens if str(t)]
        tactile = [
            s
            for s in tactile
            if any(tok in str(s).lower() for tok in tokens)
        ]

    overrides: dict[str, dict[str, object]] = {}
    for sensor_name in sorted(set(tactile)):
        model_name = recommended_model_for_sensor(
            sensor_name=sensor_name,
        )
        overrides[str(sensor_name)] = sensor_preset_for_model(model_name, sensor_name=sensor_name)
    return overrides

"""Sensor preset helpers for phase-1 P1/N1/A2 models."""

from __future__ import annotations

from typing import Dict, Iterable

from robot_grasp.robotics.robots.profiles import infer_sensor_layout
from . import defaults as sensor_defaults

_SUPPORTED_MODELS = {
    sensor_defaults.DEFAULT_SENSOR_MODEL,
    *sensor_defaults.MODELED_SENSOR_FAMILIES,
}


def _tip_params_for_model(model: str) -> dict[str, object]:
    if model == "P1":
        return {
            "young": sensor_defaults.DEFAULT_P1_TIP_YOUNG,
            "damping": sensor_defaults.DEFAULT_P1_TIP_DAMPING,
        }
    if model == "N1":
        return {
            "young": sensor_defaults.DEFAULT_N1_TIP_YOUNG,
            "damping": sensor_defaults.DEFAULT_N1_TIP_DAMPING,
        }
    if model == "A2":
        return {
            "young": sensor_defaults.DEFAULT_A2_TIP_YOUNG,
            "damping": sensor_defaults.DEFAULT_A2_TIP_DAMPING,
        }
    return {}


def _base_preset(model: str) -> Dict[str, object]:
    cfg: Dict[str, object] = {
        "model": model,
        "channel": sensor_defaults.DEFAULT_SENSOR_CHANNEL,
        "processor": sensor_defaults.default_processor_for_model(model),
    }

    if model in _SUPPORTED_MODELS:
        cfg["tip_xml"] = {
            "template_key": model,
            "params": _tip_params_for_model(model),
        }
    if model in _SUPPORTED_MODELS:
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


def sensor_preset_for_model(model_name: str, sensor_name: str = "") -> Dict[str, object]:
    model = sensor_defaults.canonical_sensor_model_name(model_name)
    if model not in _SUPPORTED_MODELS:
        cfg = {
            "model": sensor_defaults.DEFAULT_SENSOR_MODEL,
            "channel": sensor_defaults.DEFAULT_SENSOR_CHANNEL,
            "processor": sensor_defaults.DEFAULT_SENSOR_MODEL,
        }
    else:
        cfg = _base_preset(model)
        if model == "N1":
            cfg["analytical"] = _analytical_defaults()
        elif model == "A2":
            cfg["surrogate"] = _surrogate_defaults()

    if sensor_name:
        cfg["sensor_name"] = str(sensor_name)
    return cfg


def recommended_model_for_sensor(xml_rel_path: str, sensor_name: str, fallback_index: int = 0, total: int = 1) -> str:
    _ = xml_rel_path
    _ = fallback_index
    _ = total
    lname = str(sensor_name or "").lower()
    if any(tok in lname for tok in ("tactile", "touch", "tip")):
        return sensor_defaults.DEFAULT_TACTILE_SENSOR_MODEL
    return sensor_defaults.DEFAULT_SENSOR_MODEL


def auto_sensor_overrides_for_xml(
    xml_rel_path: str,
    available_sensors: Iterable[str],
    tactile_tokens: Iterable[str] | None = None,
) -> Dict[str, Dict[str, object]]:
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

    overrides: Dict[str, Dict[str, object]] = {}
    for sensor_name in sorted(set(tactile)):
        model_name = recommended_model_for_sensor(
            xml_rel_path=xml_rel_path,
            sensor_name=sensor_name,
            fallback_index=0,
            total=max(1, len(tactile)),
        )
        overrides[str(sensor_name)] = sensor_preset_for_model(model_name, sensor_name=sensor_name)
    return overrides

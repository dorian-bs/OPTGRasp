"""Factory helpers for building sensor processors from runtime config."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Mapping

from robot_grasp.robotics.sensing.electrical_catalog import (
    ELECTRICAL_PROCESSOR_HINTS,
    is_electrical_model_id,
)
from robot_grasp.robotics.sensing.models import ACModeledSensor, ElectricalPhysicsSensor, IdealSensor, ModeledDataSensor
from robot_grasp.robotics.sensing.utils import resolve_sensor_model_mat_path


AC_SENSOR_FAMILIES = {"A1", "A2", "F1", "F2", "G1", "R1", "Q1"}
PASSIVE_SENSOR_FAMILIES = {"P1", "P2", "T1", "T2"}


def infer_sensor_family(model_name: str) -> str:
    stem = Path(str(model_name or "").strip()).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_"):]
    if not stem:
        return ""
    return stem.split("_", 1)[0].upper()


def infer_is_ac_model(model_name: str) -> bool:
    if is_electrical_model_id(model_name):
        return False
    return infer_sensor_family(model_name) in AC_SENSOR_FAMILIES


def infer_is_electrical_model(model_name: str) -> bool:
    return is_electrical_model_id(model_name)


def infer_is_passive_model(model_name: str) -> bool:
    return infer_sensor_family(model_name) in PASSIVE_SENSOR_FAMILIES


def infer_default_sensor_context(model_name: str) -> dict[str, Any]:
    model = str(model_name or "").strip().lower()
    family = infer_sensor_family(model_name)
    is_electrical = infer_is_electrical_model(model_name)
    is_passive = infer_is_passive_model(model_name)

    ctx: dict[str, Any] = {
        "temperature_c": 25.0,
        "human_touch": False,
        "benchmark_mode": "normal",
        "is_ac": (family in AC_SENSOR_FAMILIES) and not is_electrical,
        "is_electrical": is_electrical,
        "is_passive": is_passive,
    }

    if model.endswith("_human"):
        ctx["human_touch"] = True
        ctx["benchmark_mode"] = "human"
    elif model.endswith("_temp"):
        ctx["benchmark_mode"] = "temp"
    elif model.endswith("_bent"):
        ctx["benchmark_mode"] = "bent"
    elif model.endswith("_straight"):
        ctx["benchmark_mode"] = "straight"

    return ctx


def _coerce_channel(cfg: Mapping[str, Any]) -> int:
    try:
        return max(0, int(cfg.get("channel", 0)))
    except (TypeError, ValueError):
        return 0


def _coerce_bool(cfg: Mapping[str, Any], key: str, default: bool) -> bool:
    value = cfg.get(key, default)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        txt = value.strip().lower()
        if txt in {"1", "true", "yes", "y", "on"}:
            return True
        if txt in {"0", "false", "no", "n", "off"}:
            return False
    return bool(default)


def build_sensor_processor(
    sensor_name: str,
    config_value: str | Mapping[str, Any],
    data_dir,
    saturate_limits: bool = True,
):
    """Build one sensor processor and normalized config from UI/runtime settings."""

    if isinstance(config_value, Mapping):
        cfg = dict(config_value)
    else:
        cfg = {"model": str(config_value)}

    model_name = str(cfg.get("model", "ideal") or "ideal").strip()
    channel_idx = _coerce_channel(cfg)

    normalized_cfg = dict(cfg)
    normalized_cfg["model"] = model_name
    normalized_cfg["channel"] = channel_idx

    if model_name.lower() == "ideal":
        return IdealSensor(), normalized_cfg, infer_default_sensor_context(model_name)

    if infer_is_passive_model(model_name):
        warnings.warn(
            (
                f"Model '{model_name}' is a passive fingertip family and has no tactile sensor channels; "
                "using IdealSensor fallback."
            ),
            RuntimeWarning,
        )
        normalized_cfg.setdefault("processor", "ideal")
        return IdealSensor(), normalized_cfg, infer_default_sensor_context(model_name)

    processor_hint = str(cfg.get("processor", cfg.get("sensor_type", "auto")) or "auto").strip().lower()
    use_electrical_model = processor_hint in ELECTRICAL_PROCESSOR_HINTS or infer_is_electrical_model(model_name)

    enable_physics = _coerce_bool(cfg, "enable_physics", True)
    enable_deformation = _coerce_bool(cfg, "enable_deformation", enable_physics)
    enable_noise = _coerce_bool(cfg, "enable_noise", enable_physics)
    try:
        noise_scale = float(cfg.get("noise_scale", 1.0))
    except (TypeError, ValueError):
        noise_scale = 1.0

    if use_electrical_model:
        processor = ElectricalPhysicsSensor(
            model_name=model_name,
            data_dir=data_dir,
            sensor_name=str(sensor_name or ""),
            processor_hint=processor_hint,
            electrical_config=cfg.get("electrical", {}),
            geometry_config=cfg.get("geometry", {}),
            noise=enable_noise,
            noise_config=cfg.get("noise", {}),
            noise_scale=max(0.0, float(noise_scale)),
            deformation=cfg.get("deformation", {}),
            enable_deformation=enable_deformation,
            saturate_limits=bool(saturate_limits),
        )
        normalized_cfg.setdefault("processor", "electrical")
        default_ctx = infer_default_sensor_context(model_name)
        return processor, normalized_cfg, default_ctx

    mat_path = resolve_sensor_model_mat_path(model_name, data_dir)
    if mat_path is None or not Path(mat_path).exists():
        raise FileNotFoundError(
            f"Missing data file for modeled sensor '{model_name}': {mat_path}. "
            "Please add it to data/sensor_models/sensor_data/."
        )

    use_ac_model = (
        processor_hint in {"ac", "ac_modeled", "eit"}
        or (processor_hint == "auto" and infer_is_ac_model(model_name))
    )

    try:
        poly_degree = int(cfg.get("poly_degree", 3))
    except (TypeError, ValueError):
        poly_degree = 3

    common_kwargs = {
        "mat_file_path": str(mat_path),
        "channel_idx": channel_idx,
        "poly_degree": poly_degree,
        "noise": enable_noise,
        "method": str(cfg.get("method", "isotonic") or "isotonic"),
        "clean_data": _coerce_bool(cfg, "clean_data", True),
        "saturate_limits": bool(saturate_limits),
        "deformation": cfg.get("deformation", {}),
        "noise_config": cfg.get("noise", {}),
        "sensor_name": str(sensor_name or ""),
        "noise_scale": max(0.0, float(noise_scale)),
        "enable_deformation": enable_deformation,
    }

    if use_ac_model:
        processor = ACModeledSensor(
            **common_kwargs,
            ac_config=cfg.get("ac", {}),
        )
    else:
        processor = ModeledDataSensor(**common_kwargs)

    default_ctx = infer_default_sensor_context(model_name)
    return processor, normalized_cfg, default_ctx

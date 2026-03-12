"""Factory helpers for building sensor processors from runtime config.

This module is intentionally simplified to an ideal-only sensor baseline.
"""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Mapping

from robot_grasp.robotics.sensing.models import IdealSensor


def infer_sensor_family(model_name: str) -> str:
    stem = Path(str(model_name or "").strip()).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_"):]
    if not stem:
        return ""
    return stem.split("_", 1)[0].upper()


def infer_is_ac_model(model_name: str) -> bool:
    _ = model_name
    return False


def infer_is_electrical_model(model_name: str) -> bool:
    _ = model_name
    return False


def infer_is_passive_model(model_name: str) -> bool:
    _ = model_name
    return False


def infer_default_sensor_context(model_name: str) -> dict[str, Any]:
    _ = model_name
    return {
        "temperature_c": 25.0,
        "human_touch": False,
        "benchmark_mode": "ideal",
        "is_ac": False,
        "is_electrical": False,
        "is_passive": False,
    }


def _coerce_channel(cfg: Mapping[str, Any]) -> int:
    try:
        return max(0, int(cfg.get("channel", 0)))
    except (TypeError, ValueError):
        return 0


def build_sensor_processor(
    sensor_name: str,
    config_value: str | Mapping[str, Any],
    data_dir,
    saturate_limits: bool = True,
):
    """Build one sensor processor and normalized config from UI/runtime settings.

    The requested model is ignored for now and all sensors use `IdealSensor`.
    """

    _ = data_dir
    _ = saturate_limits
    _ = sensor_name

    if isinstance(config_value, Mapping):
        cfg = dict(config_value)
    else:
        cfg = {"model": str(config_value)}

    requested_model = str(cfg.get("model", "ideal") or "ideal").strip()
    channel_idx = _coerce_channel(cfg)

    normalized_cfg = dict(cfg)
    normalized_cfg["model"] = "ideal"
    normalized_cfg["channel"] = channel_idx
    normalized_cfg["processor"] = "ideal"
    normalized_cfg["enable_physics"] = False
    normalized_cfg["enable_deformation"] = False
    normalized_cfg["enable_noise"] = False

    if requested_model.lower() != "ideal":
        warnings.warn(
            f"Sensor model '{requested_model}' requested but only ideal sensors are enabled. Falling back to 'ideal'.",
            RuntimeWarning,
        )

    return IdealSensor(), normalized_cfg, infer_default_sensor_context("ideal")

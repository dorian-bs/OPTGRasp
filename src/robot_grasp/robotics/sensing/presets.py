"""Sensor preset helpers for phase-1 P1/N1/A2 models."""

from __future__ import annotations

from typing import Dict, Iterable
from pathlib import Path

from robot_grasp.robotics.robots.profiles import infer_sensor_layout


def _canonical_model_name(model_name: str) -> str:
    stem = Path(str(model_name or "").strip()).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_") :]
    if not stem:
        return "ideal"
    if stem.lower() == "ideal":
        return "ideal"

    family = stem.split("_", 1)[0].upper()
    if family in {"P1", "N1", "A2"}:
        suffix = stem.split("_", 1)[1].strip().lower() if "_" in stem else "normal"
        if not suffix:
            suffix = "normal"
        return f"{family}_{suffix}"
    return stem


def sensor_preset_for_model(model_name: str, sensor_name: str = "") -> Dict[str, object]:
    model = _canonical_model_name(model_name)
    family = str(model).split("_", 1)[0].upper() if model != "ideal" else "IDEAL"

    cfg: Dict[str, object]
    if model == "ideal":
        cfg = {
            "model": "ideal",
            "channel": 0,
            "processor": "ideal",
            "enable_physics": False,
            "enable_deformation": False,
            "enable_noise": False,
        }
    elif family == "P1":
        cfg = {
            "model": model,
            "channel": 0,
            "processor": "passive",
            "enable_physics": True,
            "enable_deformation": False,
            "enable_noise": False,
        }
    elif family == "N1":
        cfg = {
            "model": model,
            "channel": 0,
            "processor": "analytical",
            "enable_physics": True,
            "enable_deformation": False,
            "enable_noise": False,
            "analytical": {
                "stiffness_n_per_m": 3000.0,
                "voltage_bias_v": 0.0,
                "voltage_gain_v_per_m": 3000.0,
                "voltage_quadratic_v_per_m2": 0.0,
                "min_voltage_v": 0.0,
                "max_voltage_v": None,
                "force_deadzone_n": 0.02,
            },
        }
    elif family == "A2":
        cfg = {
            "model": model,
            "channel": 0,
            "processor": "surrogate",
            "enable_physics": True,
            "enable_deformation": False,
            "enable_noise": False,
            "surrogate": {
                "artifact_path": "data/sensor_models/surrogate/A2_surrogate.npz",
                "output_dim": 32,
                "input_scale_xy_m": 0.01,
                "input_scale_depth_m": 0.004,
                "output_scale": 1.0,
                "scalar_mode": "l2",
                "force_to_depth_m_per_n": 3e-4,
            },
        }
    else:
        cfg = {
            "model": "ideal",
            "channel": 0,
            "processor": "ideal",
            "enable_physics": False,
            "enable_deformation": False,
            "enable_noise": False,
        }

    if sensor_name:
        cfg["sensor_name"] = str(sensor_name)
    return cfg


def recommended_model_for_sensor(xml_rel_path: str, sensor_name: str, fallback_index: int = 0, total: int = 1) -> str:
    _ = xml_rel_path
    _ = fallback_index
    _ = total
    lname = str(sensor_name or "").lower()
    if any(tok in lname for tok in ("tactile", "touch", "tip")):
        return "N1_normal"
    return "ideal"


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

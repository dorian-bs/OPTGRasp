"""Sensor preset helpers for an ideal-only sensing baseline."""

from __future__ import annotations

from typing import Dict, Iterable

from robot_grasp.robotics.robots.profiles import infer_sensor_layout


def sensor_preset_for_model(model_name: str, sensor_name: str = "") -> Dict[str, object]:
    _ = model_name
    cfg: Dict[str, object] = {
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
    _ = sensor_name
    _ = fallback_index
    _ = total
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
        overrides[str(sensor_name)] = sensor_preset_for_model("ideal", sensor_name=sensor_name)
    return overrides

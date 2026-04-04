"""Runtime module for robot_grasp.robotics.sensing.utils.

Role in runtime architecture:
    Implements tactile sensing models, presets, and helpers used for sim-to-real realism.
Key collaborators:
    - `robot_grasp.robotics.sensing.defaults`
Invariants and safety constraints:
    - Keep sensing behavior grounded in calibration-driven model assumptions.
    - Preserve explicit saturation and fallback behavior for modeled and idealized paths.
"""


import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from . import defaults as sensor_defaults


def list_sensor_model_options(data_dir):
    """Execute list sensor model options."""
    _ = data_dir
    return list(sensor_defaults.SENSOR_MODEL_OPTIONS)


def resolve_sensor_model_mat_path(model_name, data_dir):
    """Execute resolve sensor model mat path."""
    model_str = str(model_name or "").strip()
    if not model_str or model_str.lower() == sensor_defaults.DEFAULT_SENSOR_MODEL:
        return None

    root = Path(data_dir) / "sensor_data"
    if not root.exists():
        return None

    normalized = model_str.replace("\\", "/").strip("/")
    rel_parent = Path(normalized).parent
    rel_stem = Path(normalized).stem
    if rel_stem.lower().startswith("sensor_"):
        rel_stem = rel_stem[len("sensor_") :]

    if str(rel_parent) == ".":
        direct_candidates = [
            root / f"sensor_{rel_stem}.mat",
            root / f"{rel_stem}.mat",
        ]
    else:
        direct_candidates = [
            root / rel_parent / f"sensor_{rel_stem}.mat",
            root / rel_parent / f"{rel_stem}.mat",
        ]

    for path in direct_candidates:
        if path.exists():
            return path

    target_sensor_name = f"sensor_{rel_stem}.mat".lower()
    target_plain_name = f"{rel_stem}.mat".lower()
    for path in root.rglob("*.mat"):
        lname = path.name.lower()
        if lname in {target_sensor_name, target_plain_name}:
            return path

    return None


def available_sensor_names_from_xml(xml_path):
    """Return sensor names defined in an XML scene file."""

    try:
        root = ET.parse(xml_path).getroot()
        sensor_block = root.find("sensor")
        if sensor_block is None:
            return set()
        return {child.get("name") for child in sensor_block if child.get("name")}
    except (ET.ParseError, OSError, TypeError, ValueError):
        return set()


def torque_scalar(obs, key):
    """Extract scalar torque value from scalar/vector observation entries."""

    if key not in obs:
        return None
    val = obs[key]
    arr = np.array(val).flatten()
    if arr.size == 0:
        return None
    if arr.size >= 3:
        axis = int(np.argmax(np.abs(arr)))
        return float(arr[axis])
    if arr.size >= 2:
        return float(arr[1])
    return float(arr[0])


def obs_scalar(obs, key):
    """Extract scalar value from generic observation entry."""

    if key not in obs:
        return None
    arr = np.array(obs[key]).flatten()
    if arr.size == 0:
        return None
    return float(arr[0])


def pick_tactile_pair(obs, sensor_layout):
    """Pick primary/secondary tactile channel keys from observations and layout."""

    tactile_keys = [k for k in getattr(sensor_layout, "tactile_channels", []) if k in obs]
    if not tactile_keys:
        tactile_keys = sorted([k for k in obs.keys() if ("tactile" in k or "touch" in k)])
    if not tactile_keys:
        return None, None

    primary = tactile_keys[0]
    secondary = tactile_keys[1] if len(tactile_keys) > 1 else None
    return primary, secondary


def compute_side_torque_mean(obs, channels, sensor_force_signs):
    """Compute signed mean torque over a set of channel names."""

    vals = []
    for channel in channels:
        scalar = torque_scalar(obs, channel)
        if scalar is None:
            continue
        sign = float(sensor_force_signs.get(channel, 1.0))
        vals.append(sign * float(scalar))
    return float(np.mean(vals)) if vals else 0.0


def sensor_measurement_bounds(active_config, data_dir):
    """Execute sensor measurement bounds."""
    _ = active_config
    _ = data_dir
    return None


def sensor_force_bounds(active_config, data_dir):
    """Execute sensor force bounds."""
    _ = active_config
    _ = data_dir
    return None

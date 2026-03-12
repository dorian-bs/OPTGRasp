"""Sensing utility helpers for an ideal-only runtime baseline."""

import xml.etree.ElementTree as ET

import numpy as np


def list_sensor_model_options(data_dir):
    _ = data_dir
    return ["ideal"]


def resolve_sensor_model_mat_path(model_name, data_dir):
    _ = model_name
    _ = data_dir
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
    _ = active_config
    _ = data_dir
    return None


def sensor_force_bounds(active_config, data_dir):
    _ = active_config
    _ = data_dir
    return None

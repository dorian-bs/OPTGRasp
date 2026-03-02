import xml.etree.ElementTree as ET

import numpy as np
import scipy.io as sio


def available_sensor_names_from_xml(xml_path):
    try:
        root = ET.parse(xml_path).getroot()
        sensor_block = root.find("sensor")
        if sensor_block is None:
            return set()
        return {child.get("name") for child in sensor_block if child.get("name")}
    except (ET.ParseError, OSError, TypeError, ValueError):
        return set()


def torque_scalar(obs, key):
    if key not in obs:
        return None
    val = obs[key]
    arr = np.array(val).flatten()
    if arr.size == 0:
        return None
    if arr.size >= 2:
        return float(arr[1])
    return float(arr[0])


def obs_scalar(obs, key):
    if key not in obs:
        return None
    arr = np.array(obs[key]).flatten()
    if arr.size == 0:
        return None
    return float(arr[0])


def pick_tactile_pair(obs, sensor_layout):
    left_key = sensor_layout.tactile_left
    right_key = sensor_layout.tactile_right

    if left_key in obs or right_key in obs:
        return (left_key if left_key in obs else None), (right_key if right_key in obs else None)

    tactile_keys = [k for k in obs.keys() if ("tactile" in k or "touch" in k)]
    if not tactile_keys:
        return None, None

    left_key = tactile_keys[0]
    remaining = [k for k in tactile_keys if k != left_key]
    right_key = remaining[0] if remaining else None
    return left_key, right_key


def compute_side_torque_mean(obs, channels, sensor_force_signs):
    vals = []
    for channel in channels:
        scalar = torque_scalar(obs, channel)
        if scalar is None:
            continue
        sign = float(sensor_force_signs.get(channel, 1.0))
        vals.append(sign * float(scalar))
    return float(np.mean(vals)) if vals else 0.0


def sensor_measurement_bounds(active_config, data_dir):
    mins = []
    maxs = []

    for _, cfg in active_config.items():
        if not isinstance(cfg, dict):
            continue
        model_name = str(cfg.get("model", "ideal"))
        if model_name.lower() == "ideal":
            continue

        channel_idx = int(cfg.get("channel", 0))
        mat_path = data_dir / "sensors" / f"sensor_{model_name}.mat"
        if not mat_path.exists():
            continue

        try:
            data = sio.loadmat(str(mat_path))
            measurements = data.get("measurements")
            if measurements is None:
                continue

            arr = np.array(measurements)
            if arr.ndim > 1 and arr.shape[1] > 1:
                channel_idx = int(np.clip(channel_idx, 0, arr.shape[1] - 1))
                arr = arr[:, channel_idx]
            else:
                arr = arr.flatten()

            if arr.size == 0:
                continue

            mins.append(float(np.min(arr)))
            maxs.append(float(np.max(arr)))
        except (OSError, TypeError, ValueError, KeyError):
            continue

    if not mins or not maxs:
        return None

    lo = float(min(mins))
    hi = float(max(maxs))
    span = hi - lo
    margin = max(10.0, 0.08 * span) if span > 1e-9 else max(10.0, 0.05 * max(abs(hi), 1.0))
    return lo - margin, hi + margin


def sensor_force_bounds(active_config, data_dir):
    mins = []
    maxs = []

    for _, cfg in active_config.items():
        if not isinstance(cfg, dict):
            continue
        model_name = str(cfg.get("model", "ideal"))
        if model_name.lower() == "ideal":
            continue

        mat_path = data_dir / "sensors" / f"sensor_{model_name}.mat"
        if not mat_path.exists():
            continue

        try:
            data = sio.loadmat(str(mat_path))
            forces = data.get("forces")
            if forces is None:
                continue
            arr = np.array(forces).flatten()
            if arr.size == 0:
                continue
            mins.append(float(np.min(arr)))
            maxs.append(float(np.max(arr)))
        except (OSError, TypeError, ValueError, KeyError):
            continue

    if not mins or not maxs:
        return None

    lo = float(min(mins))
    hi = float(max(maxs))
    span = hi - lo
    margin = max(0.05, 0.08 * span) if span > 1e-9 else max(0.05, 0.1 * max(abs(hi), 1.0))
    return lo - margin, hi + margin

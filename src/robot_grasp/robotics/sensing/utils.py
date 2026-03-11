"""Sensing utility helpers for model discovery, XML parsing, and bounds estimation."""

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import scipy.io as sio

from robot_grasp.robotics.sensing.electrical_catalog import ELECTRICAL_MODEL_IDS


def _sensor_db_root(data_dir):
    return Path(data_dir) / "sensor_data"


def list_sensor_model_options(data_dir):
    """Return discoverable modeled sensor IDs from `data/sensor_models/sensor_data` recursively.

    IDs are normalized to be human/edit friendly and backward-compatible with
    the legacy convention:
    - `sensor_G1_normal.mat` -> `G1_normal`
    - `tactile/sensor_G1_normal.mat` -> `tactile/G1_normal`
    """
    root = _sensor_db_root(data_dir)
    if not root.exists():
        return sorted(set(ELECTRICAL_MODEL_IDS), key=lambda s: s.lower())

    models = []
    for mat_path in root.rglob("*.mat"):
        try:
            rel = mat_path.relative_to(root)
        except ValueError:
            continue

        stem = str(rel.stem)
        if stem.lower().startswith("sensor_"):
            stem = stem[len("sensor_"):]

        rel_parent = rel.parent
        if str(rel_parent) == ".":
            model_id = stem
        else:
            model_id = f"{str(rel_parent).replace('\\\\', '/')}/{stem}"
        models.append(str(model_id))

    models.extend(list(ELECTRICAL_MODEL_IDS))
    return sorted(set(models), key=lambda s: s.lower())


def resolve_sensor_model_mat_path(model_name, data_dir):
    """Resolve a sensor model identifier to a concrete `.mat` path.

    Supports:
    - Legacy IDs: `G1_normal` -> `data/sensor_models/sensor_data/sensor_G1_normal.mat`
    - Grouped IDs: `tactile/G1_normal` -> `data/sensor_models/sensor_data/tactile/sensor_G1_normal.mat`
    - Optional `.mat` extension and/or `sensor_` prefix in the provided ID.
    """
    model_str = str(model_name or "").strip()
    if not model_str or model_str.lower() == "ideal":
        return None

    root = _sensor_db_root(data_dir)
    if not root.exists():
        return None

    normalized = model_str.replace("\\", "/").strip("/")

    rel_parent = Path(normalized).parent
    rel_stem = Path(normalized).stem
    if rel_stem.lower().startswith("sensor_"):
        rel_stem = rel_stem[len("sensor_"):]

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
    """Infer global ADC measurement plotting bounds from active modeled sensors."""

    mins = []
    maxs = []

    for _, cfg in active_config.items():
        if not isinstance(cfg, dict):
            continue
        model_name = str(cfg.get("model", "ideal"))
        if model_name.lower() == "ideal":
            continue

        channel_idx = int(cfg.get("channel", 0))
        mat_path = resolve_sensor_model_mat_path(model_name, data_dir)
        if mat_path is None or not mat_path.exists():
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
    """Infer global force plotting bounds from active modeled sensors."""

    mins = []
    maxs = []

    for _, cfg in active_config.items():
        if not isinstance(cfg, dict):
            continue
        model_name = str(cfg.get("model", "ideal"))
        if model_name.lower() == "ideal":
            continue

        mat_path = resolve_sensor_model_mat_path(model_name, data_dir)
        if mat_path is None or not mat_path.exists():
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

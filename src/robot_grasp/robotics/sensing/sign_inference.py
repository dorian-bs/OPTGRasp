"""Per-sensor and gripper force sign inference from XML custom numerics.

Role in runtime architecture:
    Infers force sign conventions for sensors and grippers by reading XML
    custom numeric fields and geometry hints. Used during environment setup.
Key collaborators:
    - ``robot_grasp.config.xml.parser`` (XML root parsing, custom numerics)
Invariants and safety constraints:
    - Sensor sign conventions differ between model families — callers must
      check ``docs/design/sensor-modeling.md`` before modifying inference paths.
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
"""


from __future__ import annotations

from typing import Iterable
import re

import numpy as np

from robot_grasp.config.xml.parser import parse_xml_root, read_custom_numerics


def infer_gripper_force_sign(xml_rel_path: str) -> float:
    """Infer scalar gripper force sign from XML custom numerics and geometry hints."""

    root = parse_xml_root(xml_rel_path)
    if root is None:
        return 1.0

    numeric_values = read_custom_numerics(root)
    for key in ("gripper_force_sign", "force_control_sign", "force_sign"):
        if key in numeric_values:
            val = float(numeric_values[key])
            return -1.0 if val < 0.0 else 1.0

    distal_z_dirs = []
    for geom_name in ("left_dist_geom", "right_dist_geom"):
        geom = root.find(f".//geom[@name='{geom_name}']")
        if geom is None:
            continue
        fromto = str(geom.get("fromto") or "").strip().split()
        if len(fromto) != 6:
            continue
        try:
            z0 = float(fromto[2])
            z1 = float(fromto[5])
            dz = z1 - z0
            if abs(dz) > 1e-9:
                distal_z_dirs.append(np.sign(dz))
        except (TypeError, ValueError):
            continue

    if distal_z_dirs:
        mean_dir = float(np.mean(distal_z_dirs))
        if mean_dir > 0.0:
            return -1.0

    return 1.0


def infer_sensor_force_signs(
    xml_rel_path: str,
    sensor_names: Iterable[str],
    default_sign: float = 1.0,
) -> dict[str, float]:
    """Infer per-sensor sign map with modality and channel-level overrides."""

    def _sgn(v):
        return -1.0 if float(v) < 0.0 else 1.0

    def _normalized_sensor_key(name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")

    sign_map: dict[str, float] = {}

    for name in sensor_names:
        sign_map[str(name)] = float(default_sign)

    root = parse_xml_root(xml_rel_path)
    numeric_values = read_custom_numerics(root) if root is not None else {}

    global_sign = _sgn(numeric_values.get("sensor_force_sign", numeric_values.get("force_sensor_sign", default_sign)))
    tactile_sign = _sgn(numeric_values.get("tactile_force_sign", numeric_values.get("touch_force_sign", global_sign)))
    torque_sign = _sgn(numeric_values.get("torque_force_sign", global_sign))
    tendon_sign = _sgn(numeric_values.get("tendon_force_sign", global_sign))

    for name in list(sign_map.keys()):
        lname = str(name).lower()
        normalized_name = _normalized_sensor_key(name)
        base_sign = global_sign
        if ("tactile" in lname) or ("touch" in lname):
            base_sign = tactile_sign
        elif lname.startswith("torque_"):
            base_sign = torque_sign
        elif lname.startswith("tendon_"):
            base_sign = tendon_sign
        sign_map[name] = float(base_sign)

        channel_key = f"sensor_sign_{lname}"
        normalized_channel_key = f"sensor_sign_{normalized_name}"
        if channel_key in numeric_values:
            sign_map[name] = _sgn(numeric_values[channel_key])
        elif normalized_channel_key in numeric_values:
            sign_map[name] = _sgn(numeric_values[normalized_channel_key])

    sign_map["__tactile__"] = float(tactile_sign)
    return sign_map


__all__ = [
    "infer_gripper_force_sign",
    "infer_sensor_force_signs",
]

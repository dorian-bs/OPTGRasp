"""Runtime module for robot_grasp.config.scenarios.runtime.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.robotics.robots.profiles.infer_binding_spec`
    - `robot_grasp.config.xml.parser.parse_xml_root`
    - `robot_grasp.config.xml.parser.read_custom_numerics`
    - `robot_grasp.config.scenarios.catalog.get_scenario`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from typing import Dict, Iterable, Optional
import re

import numpy as np

from robot_grasp.robotics.robots.profiles import infer_binding_spec
from robot_grasp.config.xml.parser import parse_xml_root, read_custom_numerics
from robot_grasp.config.scenarios.catalog import get_scenario, resolve_scenario_id
from robot_grasp.config.scenarios.models import RobotBinding, ScenarioDefinition


def infer_robot_binding(xml_rel_path: str, nu: int) -> Optional[RobotBinding]:
    """Infer semantic runtime binding from XML profile and actuator count."""

    spec = infer_binding_spec(xml_rel_path=xml_rel_path, nu=nu)
    if spec is not None:
        return RobotBinding(
            binding_id=str(spec.binding_id),
            channel_to_index=dict(spec.channel_to_index),
        )
    return None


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
) -> Dict[str, float]:
    """Infer per-sensor sign map with modality and channel-level overrides."""

    def _sgn(v):
        return -1.0 if float(v) < 0.0 else 1.0

    def _normalized_sensor_key(name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")

    sign_map: Dict[str, float] = {}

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


class ScenarioPlayer:
    """Interpolate scenario trajectories and emit actuator command vectors."""

    def __init__(self):
        self.scenario_id = "manual_hold"
        self.scenario: ScenarioDefinition = get_scenario("manual_hold")
        self.binding: Optional[RobotBinding] = None
        self.nu: int = 0

    def configure(self, scenario_id: str, xml_rel_path: str, nu: int):
        """Configure active scenario and actuator binding for current robot XML."""

        self.scenario_id = resolve_scenario_id(scenario_id)
        self.scenario = get_scenario(self.scenario_id)
        self.binding = infer_robot_binding(xml_rel_path=xml_rel_path, nu=nu)
        self.nu = int(nu)

    def sample(self, t: float) -> np.ndarray:
        """Sample scenario action vector at simulation time `t`."""

        action = np.zeros(max(0, self.nu), dtype=np.float64)
        if self.binding is None or self.nu <= 0:
            return action

        channel_values: Dict[str, float] = {}
        for col_idx, channel in enumerate(self.scenario.channels):
            channel_values[str(channel)] = float(np.interp(t, self.scenario.times, self.scenario.values[:, col_idx]))

        for binding_channel in self.binding.channel_to_index.keys():
            channel = str(binding_channel)
            if channel in channel_values:
                continue

            lname = channel.lower()
            if lname in {"left_j1", "right_j1", "left_j2", "right_j2"}:
                continue

            source_left = None
            source_right = None
            if lname.endswith("_j1"):
                source_left = channel_values.get("left_j1")
                source_right = channel_values.get("right_j1")
            elif lname.endswith("_j2"):
                source_left = channel_values.get("left_j2")
                source_right = channel_values.get("right_j2")

            if source_left is None and source_right is None:
                continue
            if source_left is not None and source_right is not None:
                channel_values[channel] = -0.5 * (abs(source_left) + abs(source_right))
            elif source_left is not None:
                channel_values[channel] = -abs(float(source_left))
            elif source_right is not None:
                channel_values[channel] = -abs(float(source_right))

        for channel, channel_value in channel_values.items():
            if channel not in self.binding.channel_to_index:
                continue
            act_idx = int(self.binding.channel_to_index[channel])
            if act_idx < 0 or act_idx >= self.nu:
                continue
            action[act_idx] = float(channel_value)

        return action


__all__ = [
    "ScenarioPlayer",
    "infer_robot_binding",
    "infer_gripper_force_sign",
    "infer_sensor_force_signs",
]

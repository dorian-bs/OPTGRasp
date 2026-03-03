"""Scenario registry and runtime trajectory playback helpers.

This module defines reusable benchmark/manual scenarios as time-keyframed
channel trajectories, plus runtime helpers to:
- resolve scenario IDs (with backward-compatible aliases),
- infer robot actuator bindings from XML content,
- map scenario channels into actuator-space commands,
- infer force-sensor polarity from XML custom numerics.

Primary runtime flow:
1) UI/runtime selects a `scenario_id`.
2) `ScenarioPlayer.configure` resolves scenario + binding for current XML.
3) `ScenarioPlayer.sample` interpolates commands for simulation time `t`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence
import re

import numpy as np

from robot_grasp.config.robot_profiles import (
    default_camera_for_xml as profile_default_camera_for_xml,
    default_scenario_for_xml as profile_default_scenario_for_xml,
    infer_binding_spec,
)
from robot_grasp.utils.xml_config import parse_xml_root, read_custom_numerics


@dataclass(frozen=True)
class ScenarioDefinition:
    """Immutable scenario payload used by runtime interpolation.

    A scenario is represented as channel-wise keyframes where:
    - `times` is a monotonic time vector in seconds,
    - `values` has shape `(len(times), len(channels))`,
    - optional target-force arrays are used by force-control overlays.
    """
    scenario_id: str
    label: str
    channels: Sequence[str]
    times: np.ndarray
    values: np.ndarray
    target_force_times: Optional[np.ndarray] = None
    target_force_values: Optional[np.ndarray] = None
    default_camera: Optional[Dict[str, object]] = None


@dataclass(frozen=True)
class RobotBinding:
    """Maps semantic scenario channels to actuator indices for a robot XML."""
    binding_id: str
    channel_to_index: Dict[str, int]


_CHANNELS_5D = ("lift", "left_j1", "left_j2", "right_j1", "right_j2")

_MANUAL_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [5.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_LIFT_CYCLE_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.5, 0.00, 0.0, 0.0, 0.0, 0.0],
        [2.5, 0.00, -0.25, -0.25, 0.25, 0.25],
        [3.0, 0.00, -0.25, -0.25, 0.25, 0.25],
        [4.5, 0.10, -0.25, -0.25, 0.25, 0.25],
        [5.0, 0.10, -0.25, -0.25, 0.25, 0.25],
        [6.0, 0.00, -0.25, -0.25, 0.25, 0.25],
        [6.5, 0.00, -0.25, -0.25, 0.25, 0.25],
        [7.0, 0.00, -0.18, -0.18, 0.18, 0.18],
        [7.4, 0.00, -0.08, -0.08, 0.08, 0.08],
        [7.5, 0.00, 0.0, 0.0, 0.0, 0.0],
        [8.5, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_SQUEEZE_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [2.2, 0.00, -0.25, -0.25, 0.25, 0.25],
        [5.8, 0.00, -0.25, -0.25, 0.25, 0.25],
        [7.0, 0.00, -0.18, -0.18, 0.18, 0.18],
        [7.4, 0.00, -0.08, -0.08, 0.08, 0.08],
        [8.0, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_GRIP_PULSES_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.6, 0.00, -0.24, -0.24, 0.24, 0.24],
        [2.6, 0.00, -0.24, -0.24, 0.24, 0.24],
        [3.2, 0.00, -0.16, -0.16, 0.16, 0.16],
        [3.5, 0.00, -0.06, -0.06, 0.06, 0.06],
        [3.8, 0.00, 0.0, 0.0, 0.0, 0.0],
        [4.4, 0.00, -0.24, -0.24, 0.24, 0.24],
        [5.4, 0.00, -0.24, -0.24, 0.24, 0.24],
        [6.0, 0.00, -0.16, -0.16, 0.16, 0.16],
        [6.3, 0.00, -0.06, -0.06, 0.06, 0.06],
        [6.6, 0.00, 0.0, 0.0, 0.0, 0.0],
        [7.3, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_LIFT_CYCLE_FORCE_TARGETS = np.array(
    [
        [0.0, 0.0],
        [2.5, 1.0],
        [5.8, 1.0],
        [8.5, 0.0],
    ],
    dtype=np.float64,
)

_SQUEEZE_HOLD_FORCE_TARGETS = np.array(
    [
        [0.0, 0.0],
        [2.2, 1.0],
        [5.8, 1.0],
        [8.0, 0.0],
    ],
    dtype=np.float64,
)

_GRIP_PULSES_FORCE_TARGETS = np.array(
    [
        [0.0, 0.0],
        [1.6, 1.0],
        [3.2, 0.2],
        [4.4, 1.0],
        [6.0, 0.2],
        [7.3, 0.0],
    ],
    dtype=np.float64,
)


SCENARIO_REGISTRY: Dict[str, ScenarioDefinition] = {
    "manual_hold": ScenarioDefinition(
        scenario_id="manual_hold",
        label="Manual Hold",
        channels=_CHANNELS_5D,
        times=_MANUAL_HOLD_KEYFRAMES[:, 0],
        values=_MANUAL_HOLD_KEYFRAMES[:, 1:],
    ),
    "lift_cycle": ScenarioDefinition(
        scenario_id="lift_cycle",
        label="Lift Cycle",
        channels=_CHANNELS_5D,
        times=_LIFT_CYCLE_KEYFRAMES[:, 0],
        values=_LIFT_CYCLE_KEYFRAMES[:, 1:],
        target_force_times=_LIFT_CYCLE_FORCE_TARGETS[:, 0],
        target_force_values=_LIFT_CYCLE_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -90.0,
            "elevation": -22.0,
            "distance": 0.58,
            "lookat": [0.0, 0.03, 0.14],
        },
    ),
    "squeeze_hold": ScenarioDefinition(
        scenario_id="squeeze_hold",
        label="Squeeze Hold",
        channels=_CHANNELS_5D,
        times=_SQUEEZE_HOLD_KEYFRAMES[:, 0],
        values=_SQUEEZE_HOLD_KEYFRAMES[:, 1:],
        target_force_times=_SQUEEZE_HOLD_FORCE_TARGETS[:, 0],
        target_force_values=_SQUEEZE_HOLD_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.52,
            "lookat": [0.0, 0.02, 0.11],
        },
    ),
    "grip_pulses": ScenarioDefinition(
        scenario_id="grip_pulses",
        label="Grip Pulses",
        channels=_CHANNELS_5D,
        times=_GRIP_PULSES_KEYFRAMES[:, 0],
        values=_GRIP_PULSES_KEYFRAMES[:, 1:],
        target_force_times=_GRIP_PULSES_FORCE_TARGETS[:, 0],
        target_force_values=_GRIP_PULSES_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.52,
            "lookat": [0.0, 0.02, 0.11],
        },
    ),
}

_LEGACY_SCENARIO_ALIASES: Dict[str, str] = {
    "bench_lift": "lift_cycle",
    "bench_lift_pos": "lift_cycle",
    "bench_squeeze_hold": "squeeze_hold",
    "squeezing": "squeeze_hold",
}


def _resolve_scenario_id(scenario_id: str) -> str:
    """Normalizes a scenario ID and falls back to `manual_hold` when unknown."""
    raw_id = str(scenario_id or "").strip()
    normalized = _LEGACY_SCENARIO_ALIASES.get(raw_id, raw_id)
    if normalized in SCENARIO_REGISTRY:
        return normalized
    return "manual_hold"


ROBOT_BINDINGS: Dict[str, RobotBinding] = {
    "pincer_5d": RobotBinding(
        binding_id="pincer_5d",
        channel_to_index={
            "lift": 0,
            "left_j1": 1,
            "left_j2": 2,
            "right_j1": 3,
            "right_j2": 4,
        },
    )
}


def get_scenario(scenario_id: str) -> ScenarioDefinition:
    """Returns a scenario definition after alias normalization."""
    return SCENARIO_REGISTRY[_resolve_scenario_id(scenario_id)]


def list_scenario_ids() -> List[str]:
    """Lists canonical scenario IDs in registry order."""
    return list(SCENARIO_REGISTRY.keys())


def list_scenario_labels() -> List[str]:
    """Lists user-facing scenario labels in registry order."""
    return [SCENARIO_REGISTRY[s_id].label for s_id in list_scenario_ids()]


def scenario_id_to_label(scenario_id: str) -> str:
    """Converts a scenario ID (or alias) to its display label."""
    return get_scenario(scenario_id).label


def scenario_label_to_id(label: str) -> str:
    """Converts a display label back to a scenario ID.

    Unknown labels fall back to `manual_hold`.
    """
    for s_id, scenario in SCENARIO_REGISTRY.items():
        if scenario.label == label:
            return s_id
    return "manual_hold"


def default_scenario_for_xml(xml_rel_path: str) -> str:
    """Returns profile-driven default scenario for an XML path."""
    return profile_default_scenario_for_xml(xml_rel_path)


def default_camera_for_xml(xml_rel_path: str) -> Dict[str, object]:
    """Returns profile-driven default camera parameters for an XML path."""
    return profile_default_camera_for_xml(xml_rel_path)


def infer_robot_binding(xml_rel_path: str, nu: int) -> Optional[RobotBinding]:
    """Infers actuator binding from XML/profile metadata and actuator count.

    Returns `None` when no supported binding can be inferred.
    """
    spec = infer_binding_spec(xml_rel_path=xml_rel_path, nu=nu)
    if spec is not None:
        return RobotBinding(
            binding_id=str(spec.binding_id),
            channel_to_index=dict(spec.channel_to_index),
        )
    return None


def infer_gripper_force_sign(xml_rel_path: str) -> float:
    """
    Returns the polarity used to map controller force-space outputs to actuator-space.

    +1.0 means default polarity.
    -1.0 means inverted polarity (e.g., reversed hanging kinematics).
    """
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
    """
    Returns a per-sensor sign map for force-like sensors.

    Supported XML custom numeric names:
      - sensor_force_sign / force_sensor_sign         (global fallback)
      - tactile_force_sign / touch_force_sign         (tactile/touch sensors)
      - torque_force_sign                             (torque_* sensors)
      - tendon_force_sign                             (tendon_* sensors)
      - sensor_sign_<sensor_name_lower>              (channel override)
    """

    def _sgn(v):
        return -1.0 if float(v) < 0.0 else 1.0

    def _normalized_sensor_key(name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")

    sign_map: Dict[str, float] = {}

    for name in sensor_names:
        sign_map[str(name)] = float(default_sign)

    root = parse_xml_root(xml_rel_path)
    if root is None:
        sign_map["__tactile__"] = float(default_sign)
        return sign_map

    numeric_values = read_custom_numerics(root)
    if not numeric_values:
        sign_map["__tactile__"] = float(default_sign)
        return sign_map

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
    """Interpolates scenario trajectories into actuator command vectors.

    The player is configured per XML/actuator layout and then sampled each tick.
    It also derives middle-finger commands on 3-finger bindings from left/right
    channels when the selected scenario only defines two fingers.
    """

    def __init__(self):
        self.scenario_id = "manual_hold"
        self.scenario: ScenarioDefinition = SCENARIO_REGISTRY["manual_hold"]
        self.binding: Optional[RobotBinding] = None
        self.nu: int = 0

    def configure(self, scenario_id: str, xml_rel_path: str, nu: int):
        """Loads scenario + binding context for the active robot configuration."""
        self.scenario_id = _resolve_scenario_id(scenario_id)
        self.scenario = SCENARIO_REGISTRY[self.scenario_id]
        self.binding = infer_robot_binding(xml_rel_path=xml_rel_path, nu=nu)
        self.nu = int(nu)

    def sample(self, t: float) -> np.ndarray:
        """Samples interpolated actuator targets at time `t` (seconds)."""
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

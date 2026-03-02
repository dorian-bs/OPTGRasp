from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class BindingSpec:
    binding_id: str
    channel_to_index: Dict[str, int]


@dataclass(frozen=True)
class RobotProfile:
    profile_id: str
    xml_token: str
    default_scenario_id: Optional[str] = None
    default_camera: Optional[Dict[str, object]] = None
    default_controller_profile: Optional[str] = None


@dataclass(frozen=True)
class SensorLayout:
    tactile_left: Optional[str]
    tactile_right: Optional[str]
    torque_left: List[str]
    torque_right: List[str]
    torque_channels: List[str]


@dataclass(frozen=True)
class SensorTokenRules:
    tactile_tokens: Tuple[str, ...] = ("tactile", "touch", "fingertip")
    torque_tokens: Tuple[str, ...] = ("torque", "tendon")
    left_tokens: Tuple[str, ...] = ("left", "_l", "l_")
    right_tokens: Tuple[str, ...] = ("right", "_r", "r_")


_P5D_BINDING = BindingSpec(
    binding_id="pincer_5d",
    channel_to_index={
        "lift": 0,
        "left_j1": 1,
        "left_j2": 2,
        "right_j1": 3,
        "right_j2": 4,
    },
)

_GENERIC_5D_BINDING = BindingSpec(
    binding_id="generic_5d",
    channel_to_index={
        "lift": 0,
        "left_j1": 1,
        "left_j2": 2,
        "right_j1": 3,
        "right_j2": 4,
    },
)


_SPECIFIC_XML_CAMERA = {
    "pincer/pincer_hanging.xml": {
        "azimuth": -90.0,
        "elevation": -8.0,
        "distance": 0.72,
        "lookat": [0.0, 0.0, 0.12],
    },
    "pincer/pincer_lifting.xml": {
        "azimuth": -90.0,
        "elevation": -22.0,
        "distance": 0.58,
        "lookat": [0.0, 0.03, 0.14],
    },
    "pincer/pincer_balanced.xml": {
        "azimuth": -90.0,
        "elevation": -20.0,
        "distance": 0.56,
        "lookat": [0.0, 0.02, 0.12],
    },
}

_SPECIFIC_XML_SCENARIO = {
    "pincer/pincer_lifting.xml": "bench_lift",
}

_SPECIFIC_XML_CONTROLLER_PROFILE = {
    "pincer/pincer_balanced.xml": "pincer_balanced_diagnostics.json",
}


_PROFILES = [
    RobotProfile(
        profile_id="pincer",
        xml_token="pincer",
        default_scenario_id="manual_hold",
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.60,
            "lookat": [0.0, 0.02, 0.12],
        },
    ),
    RobotProfile(
        profile_id="robotiq_2f85",
        xml_token="robotiq_2f85",
        default_scenario_id="manual_hold",
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.60,
            "lookat": [0.0, 0.02, 0.12],
        },
    ),
]

_DEFAULT_SENSOR_RULES = SensorTokenRules()

_PROFILE_SENSOR_RULES: Dict[str, SensorTokenRules] = {
    # Rules are profile-specific so adding a new robot family only requires
    # extending this map and _PROFILES (no physics/control logic edits).
    "pincer": SensorTokenRules(
        tactile_tokens=("tactile", "touch", "fingertip"),
        torque_tokens=("torque", "tendon"),
        left_tokens=("left", "_l", "l_"),
        right_tokens=("right", "_r", "r_"),
    ),
    "robotiq_2f85": SensorTokenRules(
        tactile_tokens=("tactile", "touch", "fingertip", "pad", "tip"),
        torque_tokens=("torque", "tendon", "joint_torque"),
        left_tokens=("left", "finger_1", "f1", "_l", "l_"),
        right_tokens=("right", "finger_2", "f2", "_r", "r_"),
    ),
}

_FALLBACK_CAMERA = {
    "azimuth": -90.0,
    "elevation": -18.0,
    "distance": 0.60,
    "lookat": [0.0, 0.0, 0.10],
}


def resolve_robot_profile(xml_rel_path: str) -> Optional[RobotProfile]:
    xml_lower = str(xml_rel_path or "").lower()
    for profile in _PROFILES:
        if profile.xml_token in xml_lower:
            return profile
    return None


def default_scenario_for_xml(xml_rel_path: str) -> str:
    xml_lower = str(xml_rel_path or "").lower()
    for xml_key, scenario_id in _SPECIFIC_XML_SCENARIO.items():
        if xml_key in xml_lower:
            return scenario_id

    profile = resolve_robot_profile(xml_rel_path)
    if profile is not None and profile.default_scenario_id:
        return profile.default_scenario_id
    return "manual_hold"


def default_camera_for_xml(xml_rel_path: str) -> Dict[str, object]:
    xml_lower = str(xml_rel_path or "").lower()
    for xml_key, camera in _SPECIFIC_XML_CAMERA.items():
        if xml_key in xml_lower:
            return dict(camera)

    profile = resolve_robot_profile(xml_rel_path)
    if profile is not None and profile.default_camera is not None:
        return dict(profile.default_camera)

    return dict(_FALLBACK_CAMERA)


def default_controller_profile_for_xml(xml_rel_path: str) -> Optional[str]:
    xml_lower = str(xml_rel_path or "").lower()
    for xml_key, profile in _SPECIFIC_XML_CONTROLLER_PROFILE.items():
        if xml_key in xml_lower:
            return profile

    robot_profile = resolve_robot_profile(xml_rel_path)
    if robot_profile is None:
        return None
    return robot_profile.default_controller_profile


def infer_binding_spec(xml_rel_path: str, nu: int) -> Optional[BindingSpec]:
    profile = resolve_robot_profile(xml_rel_path)
    if profile is not None and profile.profile_id == "pincer" and nu >= 5:
        return _P5D_BINDING
    if nu >= 5:
        return _GENERIC_5D_BINDING
    return None


def sensor_rules_for_xml(xml_rel_path: str) -> SensorTokenRules:
    profile = resolve_robot_profile(xml_rel_path)
    if profile is None:
        return _DEFAULT_SENSOR_RULES
    return _PROFILE_SENSOR_RULES.get(profile.profile_id, _DEFAULT_SENSOR_RULES)


def _has_any_token(value: str, tokens: Sequence[str]) -> bool:
    lv = str(value or "").lower()
    return any(tok in lv for tok in tokens)


def _pick_tactile_pair(sensor_names: Sequence[str], rules: SensorTokenRules) -> Tuple[Optional[str], Optional[str]]:
    tactile = [s for s in sensor_names if _has_any_token(s, rules.tactile_tokens)]
    if not tactile:
        return None, None

    left = next((s for s in tactile if _has_any_token(s, rules.left_tokens)), None)
    right = next((s for s in tactile if _has_any_token(s, rules.right_tokens)), None)

    if left is None:
        left = tactile[0]
    if right is None:
        remaining = [s for s in tactile if s != left]
        right = remaining[0] if remaining else None

    return left, right


def _split_torque_by_side(sensor_names: Sequence[str], rules: SensorTokenRules) -> Tuple[List[str], List[str], List[str]]:
    torque_like = [
        s for s in sensor_names
        if _has_any_token(s, rules.torque_tokens)
    ]
    left = sorted([s for s in torque_like if _has_any_token(s, rules.left_tokens)])
    right = sorted([s for s in torque_like if _has_any_token(s, rules.right_tokens)])
    return left, right, sorted(torque_like)


def infer_sensor_layout(xml_rel_path: str, available_sensors: Sequence[str]) -> SensorLayout:
    sensor_names = [str(s) for s in available_sensors if s]
    rules = sensor_rules_for_xml(xml_rel_path)
    tactile_left, tactile_right = _pick_tactile_pair(sensor_names, rules)
    torque_left, torque_right, torque_channels = _split_torque_by_side(sensor_names, rules)

    return SensorLayout(
        tactile_left=tactile_left,
        tactile_right=tactile_right,
        torque_left=torque_left,
        torque_right=torque_right,
        torque_channels=torque_channels,
    )

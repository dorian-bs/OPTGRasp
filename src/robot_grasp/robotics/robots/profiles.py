"""Runtime module for robot_grasp.robotics.robots.profiles.

Role in runtime architecture:
    Maps robot XML morphology to runtime profile defaults and control plugin routing.
Key collaborators:
    - `robot_grasp.config.xml.parser.parse_xml_root`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from robot_grasp.config.xml.parser import parse_xml_root


@dataclass(frozen=True)
class BindingSpec:
    """Maps semantic control channels to actuator indices.

    Usage:
    - Produced by binding inference.
    - Consumed by scenario/control layers to target channels like lift/left_j1.

    Extension:
    - Add new bindings when a robot family uses a different actuator order.
    """
    binding_id: str
    channel_to_index: Dict[str, int]


@dataclass(frozen=True)
class RobotProfile:
    """Behavior bundle selected after XML-content profile detection.

    A profile is not selected from filename; it is selected by token scoring
    against XML model/name/joint/site content.

    When resolved, this profile provides default scenario/camera/controller hints.
    When not resolved, runtime falls back to generic defaults.
    """
    profile_id: str
    default_scenario_id: Optional[str] = None
    default_camera_profile: Optional[str] = None
    default_controller_profile: Optional[str] = None


@dataclass(frozen=True)
class SensorLayout:
    """Resolved sensor channel grouping used by runtime plots and control feedback.

    Generated from available sensor names + token rules.
    The runtime uses this to process tactile channels generically and aggregate
    torque by side for plotting.
    """
    tactile_channels: List[str]
    torque_left: List[str]
    torque_right: List[str]
    torque_channels: List[str]


@dataclass(frozen=True)
class SensorTokenRules:
    """Token heuristics used to infer tactile/torque left-right grouping.

    These are profile-specific naming conventions, not strict schema requirements.
    If your XML naming differs, add/update rules in _PROFILE_SENSOR_RULES.
    """
    tactile_tokens: Tuple[str, ...] = ("tactile", "touch", "fingertip")
    torque_tokens: Tuple[str, ...] = ("torque", "tendon")
    left_tokens: Tuple[str, ...] = ("left", "_l", "l_")
    right_tokens: Tuple[str, ...] = ("right", "_r", "r_")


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

_GENERIC_7D_BINDING = BindingSpec(
    binding_id="generic_7d",
    channel_to_index={
        "lift": 0,
        "left_j1": 1,
        "left_j2": 2,
        "middle_j1": 3,
        "middle_j2": 4,
        "right_j1": 5,
        "right_j2": 6,
    },
)

_GENERIC_9D_BINDING = BindingSpec(
    binding_id="generic_9d",
    channel_to_index={
        "lift": 0,
        "left_j1": 1,
        "left_j2": 2,
        "front_j1": 3,
        "front_j2": 4,
        "right_j1": 5,
        "right_j2": 6,
        "back_j1": 7,
        "back_j2": 8,
    },
)


# Shared camera presets referenced by RobotProfile.default_camera_profile.
# Add a preset once, then reuse across multiple robot profiles.
_CAMERA_PROFILES: Dict[str, Dict[str, object]] = {
    "workspace_default": {
        "azimuth": -90.0,
        "elevation": -18.0,
        "distance": 0.60,
        "lookat": [0.0, 0.0, 0.10],
    },
    "pincer_default": {
        "azimuth": -90.0,
        "elevation": -18.0,
        "distance": 0.60,
        "lookat": [0.0, 0.02, 0.12],
    },
    "pincer_hanging": {
        "azimuth": -90.0,
        "elevation": -8.0,
        "distance": 0.72,
        "lookat": [0.0, 0.0, 0.25],
    },
}

# Canonical behavior bundles that can be selected by profile detection.
# To support a new robot family, add a RobotProfile here and matching tokens
# in _PROFILE_SIGNATURE_TOKENS.
_PROFILES: Tuple[RobotProfile, ...] = (
    RobotProfile(
        profile_id="pincer",
        default_scenario_id="manual_hold",
        default_camera_profile="pincer_default",
    ),
    RobotProfile(
        profile_id="pincer_hanging",
        default_scenario_id="manual_hold",
        default_camera_profile="pincer_hanging",
    ),
    RobotProfile(
        profile_id="pincer_three_finger",
        default_scenario_id="manual_hold",
        default_camera_profile="pincer_default",
    ),
    RobotProfile(
        profile_id="pincer_four_finger_cube",
        default_scenario_id="manual_hold",
        default_camera_profile="pincer_default",
    ),
    RobotProfile(
        profile_id="robotiq_2f85",
        default_scenario_id="manual_hold",
        default_camera_profile="pincer_default",
    ),
)

_PROFILE_BY_ID: Dict[str, RobotProfile] = {p.profile_id: p for p in _PROFILES}

# XML-content signatures used for profile detection.
# Detection chooses the profile with highest token hit count.
# Keep tokens distinctive to avoid ambiguous matches.
_PROFILE_SIGNATURE_TOKENS: Dict[str, Tuple[str, ...]] = {
    "pincer": ("pincer", "lift_joint", "left_j1", "right_j1", "left_j2", "right_j2"),
    "pincer_hanging": ("pincer", "lift_joint", "left_j1", "right_j1", "left_j2", "right_j2", "hanging", "reversed"),
    "pincer_three_finger": ("pincer", "three_finger", "lift_joint", "left_j1", "middle_j1", "right_j1", "middle_j2"),
    "pincer_four_finger_cube": ("pincer", "four_finger", "cube", "lift_joint", "left_j1", "front_j1", "right_j1", "back_j1"),
    "robotiq_2f85": ("robotiq", "2f85", "finger_1", "finger_2", "left_driver", "right_driver"),
}

_DEFAULT_SENSOR_RULES = SensorTokenRules()

# Optional per-profile sensor naming rules.
# If a resolved profile is not listed here, _DEFAULT_SENSOR_RULES are used.
_PROFILE_SENSOR_RULES: Dict[str, SensorTokenRules] = {
    "robotiq_2f85": SensorTokenRules(
        tactile_tokens=("tactile", "touch", "fingertip", "pad", "tip"),
        torque_tokens=("torque", "tendon", "joint_torque"),
        left_tokens=("left", "finger_1", "f1", "_l", "l_"),
        right_tokens=("right", "finger_2", "f2", "_r", "r_"),
    ),
}

def _camera_profile(profile_name: str) -> Dict[str, object]:
    return dict(_CAMERA_PROFILES.get(profile_name, _CAMERA_PROFILES["workspace_default"]))


def _profile_token_hits(blob: str) -> Dict[str, List[str]]:
    hits: Dict[str, List[str]] = {}
    for profile_id, tokens in _PROFILE_SIGNATURE_TOKENS.items():
        matched = [tok for tok in tokens if tok and tok in blob]
        hits[profile_id] = matched
    return hits


def _best_profile_id_for_blob(blob: str) -> Optional[str]:
    best_profile: Optional[str] = None
    best_score = 0
    for profile_id, tokens in _PROFILE_SIGNATURE_TOKENS.items():
        score = sum(1 for token in tokens if token and token in blob)
        if score > best_score:
            best_score = score
            best_profile = profile_id
    return best_profile if best_score > 0 else None


def _xml_signature_blob(xml_rel_path: str) -> Tuple[str, bool]:
    xml_rel = str(xml_rel_path or "").strip().lower()
    root = parse_xml_root(xml_rel_path)
    if root is None:
        return xml_rel, False

    parts: List[str] = [xml_rel] if xml_rel else []
    model_name = str(root.get("model") or "").strip().lower()
    if model_name:
        parts.append(model_name)

    for elem in root.iter():
        name = str(elem.get("name") or "").strip().lower()
        if name:
            parts.append(name)
        joint = str(elem.get("joint") or "").strip().lower()
        if joint:
            parts.append(joint)
        site = str(elem.get("site") or "").strip().lower()
        if site:
            parts.append(site)

    return " ".join(parts), True


@lru_cache(maxsize=128)
def _resolve_robot_profile_id(xml_rel_path: str) -> Optional[str]:
    blob, _ = _xml_signature_blob(xml_rel_path)
    if not blob:
        return None
    return _best_profile_id_for_blob(blob)


def resolve_robot_profile(xml_rel_path: str) -> Optional[RobotProfile]:
    """Resolve robot profile from XML signature tokens."""

    profile_id = _resolve_robot_profile_id(str(xml_rel_path or ""))
    if not profile_id:
        return None
    return _PROFILE_BY_ID.get(profile_id)


def profile_detection_report(xml_rel_path: str) -> Dict[str, object]:
    """Return verbose profile-detection diagnostics for runtime debugging."""

    xml_rel_path = str(xml_rel_path or "")
    blob, xml_parse_ok = _xml_signature_blob(xml_rel_path)
    token_hits = _profile_token_hits(blob)
    token_scores = {k: len(v) for k, v in token_hits.items()}
    detected_profile_id = _resolve_robot_profile_id(xml_rel_path)
    profile_obj = _PROFILE_BY_ID.get(str(detected_profile_id or ""))

    camera_profile = "workspace_default"
    scenario_id = "manual_hold"
    if profile_obj is not None:
        if profile_obj.default_camera_profile:
            camera_profile = str(profile_obj.default_camera_profile)
        if profile_obj.default_scenario_id:
            scenario_id = str(profile_obj.default_scenario_id)

    return {
        "xml_file": xml_rel_path,
        "xml_parse_ok": bool(xml_parse_ok),
        "detected_profile_id": detected_profile_id,
        "profile_resolved": bool(profile_obj is not None),
        "detected_token_score": int(token_scores.get(str(detected_profile_id), 0)) if detected_profile_id else 0,
        "token_scores": token_scores,
        "token_hits": token_hits,
        "camera_profile": camera_profile,
        "scenario_id": scenario_id,
        "sensor_rules_profile": str(profile_obj.profile_id) if profile_obj is not None else "default",
        "using_fallback_defaults": bool(profile_obj is None),
    }


def default_scenario_for_xml(xml_rel_path: str) -> str:
    """Return default scenario id associated with resolved XML profile."""

    profile = resolve_robot_profile(xml_rel_path)
    if profile is not None and profile.default_scenario_id:
        return profile.default_scenario_id
    return "manual_hold"


def default_camera_for_xml(xml_rel_path: str) -> Dict[str, object]:
    """Return default camera configuration for resolved XML profile."""

    profile = resolve_robot_profile(xml_rel_path)
    if profile is not None and profile.default_camera_profile:
        return _camera_profile(profile.default_camera_profile)

    return _camera_profile("workspace_default")


def default_controller_profile_for_xml(xml_rel_path: str) -> Optional[str]:
    """Return linked controller profile for XML path if one is configured."""
    robot_profile = resolve_robot_profile(xml_rel_path)
    if robot_profile is None:
        return None
    return robot_profile.default_controller_profile


def infer_binding_spec(xml_rel_path: str, nu: int) -> Optional[BindingSpec]:
    """Infer semantic actuator binding spec from actuator count."""

    _ = xml_rel_path

    if nu >= 9:
        return _GENERIC_9D_BINDING
    if nu >= 7:
        return _GENERIC_7D_BINDING
    if nu >= 5:
        return _GENERIC_5D_BINDING
    return None


def sensor_rules_for_xml(xml_rel_path: str) -> SensorTokenRules:
    """Return sensor token rules to use for XML/profile-specific naming."""

    profile = resolve_robot_profile(xml_rel_path)
    if profile is None:
        return _DEFAULT_SENSOR_RULES
    return _PROFILE_SENSOR_RULES.get(profile.profile_id, _DEFAULT_SENSOR_RULES)


def _has_any_token(value: str, tokens: Sequence[str]) -> bool:
    lv = str(value or "").lower()
    return any(tok in lv for tok in tokens)


def _split_torque_by_side(sensor_names: Sequence[str], rules: SensorTokenRules) -> Tuple[List[str], List[str], List[str]]:
    torque_like = [
        s for s in sensor_names
        if _has_any_token(s, rules.torque_tokens)
    ]
    left = sorted([s for s in torque_like if _has_any_token(s, rules.left_tokens)])
    right = sorted([s for s in torque_like if _has_any_token(s, rules.right_tokens)])
    return left, right, sorted(torque_like)


def infer_sensor_layout(xml_rel_path: str, available_sensors: Sequence[str]) -> SensorLayout:
    """Infer tactile/torque sensor layout groups from available sensor names."""

    sensor_names = [str(s) for s in available_sensors if s]
    rules = sensor_rules_for_xml(xml_rel_path)
    tactile_channels = sorted([s for s in sensor_names if _has_any_token(s, rules.tactile_tokens)])
    torque_left, torque_right, torque_channels = _split_torque_by_side(sensor_names, rules)

    return SensorLayout(
        tactile_channels=tactile_channels,
        torque_left=torque_left,
        torque_right=torque_right,
        torque_channels=torque_channels,
    )

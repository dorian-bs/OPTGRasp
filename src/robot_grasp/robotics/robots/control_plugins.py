"""Runtime module for robot_grasp.robotics.robots.control_plugins.

Role in runtime architecture:
    Maps robot XML morphology to runtime profile defaults and control plugin routing.
Key collaborators:
    - `robot_grasp.robotics.robots.profiles.resolve_robot_profile`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from robot_grasp.robotics.robots.profiles import resolve_robot_profile


@dataclass(frozen=True)
class RobotControlPlugin:
    """Declarative robot-control manifest used by runtime control plumbing.

    This manifest is intentionally lightweight and morphology-focused so that
    onboarding a new robot is mostly data configuration rather than runtime code
    edits.
    """

    plugin_id: str
    profile_ids: Tuple[str, ...] = tuple()
    xml_tokens: Tuple[str, ...] = tuple()
    tactile_sensor_tokens: Tuple[str, ...] = ("tactile", "touch", "fingertip")
    gripper_actuator_tokens: Tuple[str, ...] = ("finger", "grip", "claw", "j1", "j2", "prox", "dist")
    preferred_grasp_site_tokens: Tuple[str, ...] = ("grasp", "pinch", "tcp", "ee", "target", "contact", "center")
    excluded_task_actuator_tokens: Tuple[str, ...] = ("finger", "grip", "claw", "prox", "dist")


_GENERIC_PLUGIN = RobotControlPlugin(plugin_id="generic")

_REGISTERED_PLUGINS: Tuple[RobotControlPlugin, ...] = (
    RobotControlPlugin(
        plugin_id="pincer_family",
        profile_ids=("pincer", "pincer_hanging", "pincer_three_finger", "pincer_four_finger_cube"),
        xml_tokens=("pincer",),
        tactile_sensor_tokens=("tactile", "touch", "fingertip", "tip", "pad"),
        gripper_actuator_tokens=("finger", "grip", "claw", "j1", "j2", "prox", "dist", "front", "back", "middle"),
        preferred_grasp_site_tokens=("grasp", "pinch", "center", "fingertip", "tip"),
        excluded_task_actuator_tokens=("finger", "grip", "claw", "prox", "dist", "tip", "pad"),
    ),
    RobotControlPlugin(
        plugin_id="robotiq_2f85",
        profile_ids=("robotiq_2f85",),
        xml_tokens=("robotiq", "2f85"),
        tactile_sensor_tokens=("tactile", "touch", "fingertip", "tip", "pad"),
        gripper_actuator_tokens=("finger", "grip", "claw", "driver", "inner", "outer", "knuckle"),
        preferred_grasp_site_tokens=("grasp", "pinch", "tcp", "tip", "pad"),
        excluded_task_actuator_tokens=("finger", "grip", "claw", "driver", "inner", "outer", "knuckle"),
    ),
)


def list_robot_control_plugins() -> List[RobotControlPlugin]:
    """Return all registered control plugins."""

    return list(_REGISTERED_PLUGINS)


def _xml_match_score(xml_rel_path: str, tokens: Sequence[str]) -> int:
    blob = str(xml_rel_path or "").strip().lower()
    if not blob:
        return 0
    return sum(1 for token in tokens if str(token or "") and str(token).lower() in blob)


@lru_cache(maxsize=256)
def resolve_robot_control_plugin(xml_rel_path: str) -> RobotControlPlugin:
    """Resolve best plugin for an XML path using profile and token matching."""

    xml_rel = str(xml_rel_path or "")
    profile = resolve_robot_profile(xml_rel)
    profile_id = str(profile.profile_id) if profile is not None else ""

    best_plugin: Optional[RobotControlPlugin] = None
    best_score = -1

    for plugin in _REGISTERED_PLUGINS:
        score = 0
        if profile_id and profile_id in plugin.profile_ids:
            score += 100
        score += _xml_match_score(xml_rel, plugin.xml_tokens)
        if score > best_score:
            best_score = score
            best_plugin = plugin

    if best_plugin is None or best_score <= 0:
        return _GENERIC_PLUGIN
    return best_plugin


def plugin_detection_report(xml_rel_path: str) -> Dict[str, object]:
    """Return debug report describing plugin resolution outcome."""

    xml_rel = str(xml_rel_path or "")
    profile = resolve_robot_profile(xml_rel)
    plugin = resolve_robot_control_plugin(xml_rel)

    profile_id = str(profile.profile_id) if profile is not None else ""
    profile_match = profile_id in plugin.profile_ids

    return {
        "xml_file": xml_rel,
        "plugin_id": str(plugin.plugin_id),
        "plugin_profile_match": bool(profile_match),
        "plugin_xml_token_score": int(_xml_match_score(xml_rel, plugin.xml_tokens)),
        "plugin_is_generic": bool(str(plugin.plugin_id) == "generic"),
    }

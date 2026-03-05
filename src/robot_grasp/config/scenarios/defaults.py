from __future__ import annotations

from typing import Dict

from robot_grasp.config.robot_profiles import (
    default_camera_for_xml as profile_default_camera_for_xml,
    default_scenario_for_xml as profile_default_scenario_for_xml,
)


def default_scenario_for_xml(xml_rel_path: str) -> str:
    return profile_default_scenario_for_xml(xml_rel_path)


def default_camera_for_xml(xml_rel_path: str) -> Dict[str, object]:
    return profile_default_camera_for_xml(xml_rel_path)

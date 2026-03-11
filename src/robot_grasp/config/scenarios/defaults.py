"""Scenario/camera default adapters sourced from robot profile resolution."""

from __future__ import annotations

from typing import Dict

from robot_grasp.robotics.robots.profiles import (
    default_camera_for_xml as profile_default_camera_for_xml,
    default_scenario_for_xml as profile_default_scenario_for_xml,
)


def default_scenario_for_xml(xml_rel_path: str) -> str:
    """Return default scenario id for a given XML path."""

    return profile_default_scenario_for_xml(xml_rel_path)


def default_camera_for_xml(xml_rel_path: str) -> Dict[str, object]:
    """Return default camera configuration for a given XML path."""

    return profile_default_camera_for_xml(xml_rel_path)

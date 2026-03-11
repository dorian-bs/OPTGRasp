"""Scenario-to-actuator binding inference adapters."""

from __future__ import annotations

from typing import Optional

from robot_grasp.robotics.robots.profiles import infer_binding_spec
from robot_grasp.config.scenarios.types import RobotBinding


def infer_robot_binding(xml_rel_path: str, nu: int) -> Optional[RobotBinding]:
    """Infer semantic runtime binding from XML profile and actuator count."""

    spec = infer_binding_spec(xml_rel_path=xml_rel_path, nu=nu)
    if spec is not None:
        return RobotBinding(
            binding_id=str(spec.binding_id),
            channel_to_index=dict(spec.channel_to_index),
        )
    return None

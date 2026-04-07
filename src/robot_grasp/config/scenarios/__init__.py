"""Runtime module for robot_grasp.config.scenarios.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.scenarios.catalog.default_camera_for_xml`
    - `robot_grasp.config.scenarios.catalog.default_scenario_for_xml`
    - `robot_grasp.config.scenarios.catalog.get_scenario`
    - `robot_grasp.config.scenarios.catalog.list_scenario_ids`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

from .catalog import (
    get_scenario,
    list_scenario_ids,
    list_scenario_labels,
    scenario_id_to_label,
    scenario_label_to_id,
)
from .models import RobotBinding, ScenarioDefinition
from .runtime import (
    ScenarioPlayer,
    infer_gripper_force_sign,
    infer_robot_binding,
    infer_sensor_force_signs,
)
from robot_grasp.robotics.robots.profiles import (
    default_camera_for_xml,
    default_scenario_for_xml,
)

__all__ = [
    "ScenarioDefinition",
    "RobotBinding",
    "ScenarioPlayer",
    "get_scenario",
    "list_scenario_ids",
    "list_scenario_labels",
    "scenario_id_to_label",
    "scenario_label_to_id",
    "default_scenario_for_xml",
    "default_camera_for_xml",
    "infer_robot_binding",
    "infer_gripper_force_sign",
    "infer_sensor_force_signs",
]

"""Runtime module for robot_grasp.robotics.robots.

Role in runtime architecture:
    Maps robot XML morphology to runtime profile defaults and control plugin routing.
Key collaborators:
    - `robot_grasp.robotics.robots.control_plugins.RobotControlPlugin`
    - `robot_grasp.robotics.robots.control_plugins.list_robot_control_plugins`
    - `robot_grasp.robotics.robots.control_plugins.plugin_detection_report`
    - `robot_grasp.robotics.robots.control_plugins.resolve_robot_control_plugin`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

from .control_plugins import (
    RobotControlPlugin,
    list_robot_control_plugins,
    plugin_detection_report,
    resolve_robot_control_plugin,
)
from .profiles import (
    BindingSpec,
    RobotProfile,
    SensorLayout,
    SensorTokenRules,
    default_camera_for_xml,
    default_controller_profile_for_xml,
    default_scenario_for_xml,
    infer_binding_spec,
    infer_sensor_layout,
    profile_detection_report,
    resolve_robot_profile,
)

__all__ = [
    "BindingSpec",
    "RobotProfile",
    "SensorLayout",
    "SensorTokenRules",
    "resolve_robot_profile",
    "profile_detection_report",
    "default_scenario_for_xml",
    "default_camera_for_xml",
    "default_controller_profile_for_xml",
    "infer_binding_spec",
    "infer_sensor_layout",
    "RobotControlPlugin",
    "list_robot_control_plugins",
    "resolve_robot_control_plugin",
    "plugin_detection_report",
]

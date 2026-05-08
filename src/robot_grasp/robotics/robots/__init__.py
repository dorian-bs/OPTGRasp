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

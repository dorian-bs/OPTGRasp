"""Runtime module for robot_grasp.robotics.sensing.

Role in runtime architecture:
    Implements tactile sensing models, presets, and helpers used for sim-to-real realism.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep sensing behavior grounded in calibration-driven model assumptions.
    - Preserve explicit saturation and fallback behavior for modeled and idealized paths.
"""

"""Runtime module for robot_grasp.config.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.paths.CONTROLLER_CONFIG_DIR`
    - `robot_grasp.config.paths.RUNTIME_PERSISTENCE_DIR`
    - `robot_grasp.config.paths.OPTIMIZATION_RESULTS_DIR`
    - `robot_grasp.config.paths.DATA_DIR`
    - `robot_grasp.config.paths.PLOTS_DIR`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

from .paths import (
    ASSETS_DIR,
    CONTROLLER_CONFIG_DIR,
    DATA_DIR,
    OPTIMIZATION_RESULTS_DIR,
    PLOTS_DIR,
    ROOT_DIR,
    RUNTIME_PERSISTENCE_DIR,
)

__all__ = [
    "ROOT_DIR",
    "ASSETS_DIR",
    "DATA_DIR",
    "PLOTS_DIR",
    "CONTROLLER_CONFIG_DIR",
    "RUNTIME_PERSISTENCE_DIR",
    "OPTIMIZATION_RESULTS_DIR",
]

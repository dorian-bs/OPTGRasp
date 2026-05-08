"""Runtime module for robot_grasp.ui.runtime.

Role in runtime architecture:
    Provides supporting runtime utilities for the OPT simulator codebase.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


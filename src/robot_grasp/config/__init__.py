"""Runtime module for robot_grasp.config.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.paths.RUNTIME_PERSISTENCE_DIR`
    - `robot_grasp.config.paths.RUNTIME_PERSISTENCE_DIR`
    - `robot_grasp.config.paths.OPTIMIZATION_RESULTS_DIR`
    - `robot_grasp.config.paths.DATA_DIR`
    - `robot_grasp.config.paths.PLOTS_DIR`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

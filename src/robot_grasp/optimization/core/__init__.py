"""Runtime module for robot_grasp.optimization.core.

Role in runtime architecture:
    Orchestrates optimization variables, scoring, and batch evaluation workflows.
Key collaborators:
    - `robot_grasp.optimization.core.evolution.build_optimization_evolution_spec`
    - `robot_grasp.optimization.core.evolution.candidate_to_vector`
    - `robot_grasp.optimization.core.evolution.clip_candidate`
    - `robot_grasp.optimization.core.evolution.clip_range`
    - `robot_grasp.optimization.core.cross_validation.ScenarioCrossValidator`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

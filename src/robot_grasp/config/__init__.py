"""Configuration layer for paths, logging, scenarios, and XML processing.

Role in runtime architecture:
    Namespace package exposing deterministic filesystem paths, structured
    logging setup, scenario catalog, and MuJoCo XML utilities to all higher
    layers (robotics, simulator, optimization, UI).
Key collaborators:
    - ``robot_grasp.config.paths`` (filesystem constants)
    - ``robot_grasp.config.runtime_logging`` (structured logging bootstrap)
    - ``robot_grasp.config.scenarios`` (scenario definitions and playback)
    - ``robot_grasp.config.xml`` (XML parsing and building)
Invariants and safety constraints:
    - config/ must not import from robotics/ at module level.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

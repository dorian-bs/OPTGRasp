"""XML parsing and building utilities for MuJoCo scene configuration.

Role in runtime architecture:
    Provides XML parsing, path resolution, and active-scene building for
    the simulation environment. Pure foundation layer with no robotics imports.
Key collaborators:
    - ``robot_grasp.config.xml.builder.build_active_xml``
    - ``robot_grasp.config.xml.parser.asset_xml_path``
    - ``robot_grasp.config.xml.parser.parse_xml_root``
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

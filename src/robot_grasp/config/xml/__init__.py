"""Runtime module for robot_grasp.config.xml.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.xml.builder.build_active_xml`
    - `robot_grasp.config.xml.controls.infer_runtime_actuator_controls`
    - `robot_grasp.config.xml.parser.asset_xml_path`
    - `robot_grasp.config.xml.parser.parse_xml_root`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

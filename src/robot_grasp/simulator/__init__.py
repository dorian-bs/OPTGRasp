"""MuJoCo simulation environment and contact analysis for tactile grasping.

Role in runtime architecture:
    Bridge MuJoCo stepping, reset semantics, and sensor/control integration
    for both the interactive UI and headless optimization runtime loops.
Key collaborators:
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv``
    - ``robot_grasp.simulator.contact_analysis.ContactAnalyzer``
Invariants and safety constraints:
    - Preserve deterministic reset lifecycle and scenario synchronization semantics.
    - Keep XML path and XML string loading behavior consistent and explicit.
"""

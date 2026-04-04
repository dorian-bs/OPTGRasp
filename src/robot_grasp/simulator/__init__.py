"""Runtime module for robot_grasp.simulator.

Role in runtime architecture:
    Bridges MuJoCo stepping, reset semantics, and sensor/control integration for runtime execution.
Key collaborators:
    - `robot_grasp.simulator.pinch_task.PinchTaskEnv`
Invariants and safety constraints:
    - Preserve deterministic reset lifecycle and scenario synchronization semantics.
    - Keep XML path and XML string loading behavior consistent and explicit.
"""


from .pinch_task import PinchTaskEnv

__all__ = ["PinchTaskEnv"]

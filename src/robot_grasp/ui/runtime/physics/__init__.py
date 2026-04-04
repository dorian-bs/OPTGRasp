"""Runtime module for robot_grasp.ui.runtime.physics.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.ui.runtime.physics.thread.PhysicsThread`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


from .thread import PhysicsThread

__all__ = ["PhysicsThread"]

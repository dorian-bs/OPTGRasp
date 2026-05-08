"""Runtime module for robot_grasp.ui.runtime.physics.mixins.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.ui.runtime.physics.mixins.actuation.PhysicsThreadActuationMixin`
    - `robot_grasp.ui.runtime.physics.mixins.bootstrap.PhysicsThreadBootstrapMixin`
    - `robot_grasp.ui.runtime.physics.mixins.control_lifecycle.PhysicsThreadControlLifecycleMixin`
    - `robot_grasp.ui.runtime.physics.mixins.env.PhysicsThreadEnvMixin`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

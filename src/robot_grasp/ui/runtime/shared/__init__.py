"""Runtime module for robot_grasp.ui.runtime.shared.

Role in runtime architecture:
    Defines cross-thread runtime state contracts shared between UI and physics threads.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.defaults`
    - `robot_grasp.ui.runtime.shared.camera.apply_camera_config_to_state`
    - `robot_grasp.ui.runtime.shared.state.SharedState`
    - `robot_grasp.ui.runtime.shared.persistence.PersistenceService`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


from . import defaults
from .camera import apply_camera_config_to_state
from .persistence import PersistenceService
from .state import PhysicsStateSnapshot, SharedState

__all__ = ["PhysicsStateSnapshot", "PersistenceService", "SharedState", "defaults", "apply_camera_config_to_state"]

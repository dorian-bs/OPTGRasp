"""Runtime module for robot_grasp.ui.dashboard.mixins.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.ui.dashboard.mixins.camera.UICameraMixin`
    - `robot_grasp.ui.dashboard.mixins.controls.UIControlsMixin`
    - `robot_grasp.ui.dashboard.mixins.layout.UILayoutMixin`
    - `robot_grasp.ui.dashboard.mixins.persistence.UIPersistenceMixin`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

from .camera import UICameraMixin
from .controls import UIControlsMixin
from .layout import UILayoutMixin
from .persistence import UIPersistenceMixin
from .plotting import UIPlottingMixin
from .runtime import UIRuntimeMixin

__all__ = [
    "UICameraMixin",
    "UIControlsMixin",
    "UILayoutMixin",
    "UIPersistenceMixin",
    "UIPlottingMixin",
    "UIRuntimeMixin",
]

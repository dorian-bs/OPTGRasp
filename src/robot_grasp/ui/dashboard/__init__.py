"""Runtime module for robot_grasp.ui.dashboard.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.ui.dashboard.manager.UIManager`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

from .manager import UIManager

__all__ = ["UIManager"]

"""Runtime module for robot_grasp.ui.

Role in runtime architecture:
    Provides supporting runtime utilities for the OPT simulator codebase.
Key collaborators:
    - `robot_grasp.ui.dashboard.UIManager`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

from .dashboard import UIManager

__all__ = ["UIManager"]

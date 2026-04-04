"""Runtime module for robot_grasp.config.scenarios.models.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Sequence

import numpy as np


@dataclass(frozen=True)
class ScenarioDefinition:
    """Time-parameterized actuator scenario definition with optional force targets."""

    scenario_id: str
    label: str
    channels: Sequence[str]
    times: np.ndarray
    values: np.ndarray
    target_force_times: Optional[np.ndarray] = None
    target_force_values: Optional[np.ndarray] = None
    default_camera: Optional[Dict[str, object]] = None


@dataclass(frozen=True)
class RobotBinding:
    """Mapping from semantic scenario channels to actuator indices."""

    binding_id: str
    channel_to_index: Dict[str, int]


__all__ = ["ScenarioDefinition", "RobotBinding"]

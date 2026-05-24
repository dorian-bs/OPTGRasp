"""Immutable data models for scenario definitions and robot bindings.

Role in runtime architecture:
    Define the canonical ``ScenarioDefinition`` and ``RobotBinding`` value
    objects consumed by scenario playback, optimization fitness, and UI display.
Key collaborators:
    - ``robot_grasp.config.scenarios.catalog`` (populates ``ScenarioDefinition`` from JSON)
    - ``robot_grasp.config.scenarios.runtime.ScenarioPlayer`` (interpolates trajectories)
Invariants and safety constraints:
    - Both dataclasses are frozen -- instances are safe to share across threads.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


SCENARIO_KIND_FORCE_TARGET = "force_target"
SCENARIO_KIND_POSITION_TRAJECTORY = "position_trajectory"
SCENARIO_KINDS: frozenset[str] = frozenset(
    {SCENARIO_KIND_FORCE_TARGET, SCENARIO_KIND_POSITION_TRAJECTORY}
)
DEFAULT_SCENARIO_ID = "squeeze_hold"
DEFAULT_SCENARIO_END_TIME_S = 8.0
SCENARIO_END_TIME_MIN_S = 0.25
SCENARIO_END_TIME_MAX_S = 60.0


@dataclass(frozen=True)
class ScenarioDefinition:
    """Time-parameterized actuator scenario definition with optional force targets."""

    scenario_id: str
    label: str
    channels: Sequence[str]
    times: np.ndarray
    values: np.ndarray
    target_force_times: np.ndarray | None = None
    target_force_values: np.ndarray | None = None
    default_camera: dict[str, object] | None = None
    kind: str = SCENARIO_KIND_FORCE_TARGET


@dataclass(frozen=True)
class RobotBinding:
    """Mapping from semantic scenario channels to actuator indices."""

    binding_id: str
    channel_to_index: dict[str, int]


__all__ = [
    "ScenarioDefinition",
    "RobotBinding",
    "SCENARIO_KIND_FORCE_TARGET",
    "SCENARIO_KIND_POSITION_TRAJECTORY",
    "SCENARIO_KINDS",
    "DEFAULT_SCENARIO_ID",
    "DEFAULT_SCENARIO_END_TIME_S",
    "SCENARIO_END_TIME_MIN_S",
    "SCENARIO_END_TIME_MAX_S",
]

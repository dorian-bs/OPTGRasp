"""Scenario definitions and trajectory playback for tactile grasp simulation.

Role in runtime architecture:
    Public facade for scenario catalog and runtime playback. Provides
    scenario lookup, label conversion, and the ScenarioPlayer for
    trajectory interpolation.
Key collaborators:
    - ``robot_grasp.config.scenarios.catalog`` (registry, lookup)
    - ``robot_grasp.config.scenarios.runtime`` (ScenarioPlayer)
    - ``robot_grasp.config.scenarios.models`` (data types)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
    - config/ must not import from robotics/ at module level.
"""

from .catalog import (
    get_scenario,
    is_position_trajectory_scenario,
    list_scenario_ids,
    list_scenario_labels,
    scenario_id_to_label,
    scenario_label_to_id,
    scenario_to_dict,
)
from .models import RobotBinding, ScenarioDefinition
from .runtime import (
    ScenarioPlayer,
)

__all__ = [
    "ScenarioDefinition",
    "RobotBinding",
    "ScenarioPlayer",
    "get_scenario",
    "is_position_trajectory_scenario",
    "list_scenario_ids",
    "list_scenario_labels",
    "scenario_id_to_label",
    "scenario_label_to_id",
    "scenario_to_dict",
]

"""Scenario playback engine that maps scripted channels to actuator actions."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from robot_grasp.benchmarks.scenarios.binding import infer_robot_binding
from robot_grasp.benchmarks.scenarios.registry import get_scenario, resolve_scenario_id
from robot_grasp.benchmarks.scenarios.types import RobotBinding, ScenarioDefinition


class ScenarioPlayer:
    """Interpolate scenario trajectories and emit actuator command vectors."""

    def __init__(self):
        self.scenario_id = "manual_hold"
        self.scenario: ScenarioDefinition = get_scenario("manual_hold")
        self.binding: Optional[RobotBinding] = None
        self.nu: int = 0

    def configure(self, scenario_id: str, xml_rel_path: str, nu: int):
        """Configure active scenario and actuator binding for current robot XML."""

        self.scenario_id = resolve_scenario_id(scenario_id)
        self.scenario = get_scenario(self.scenario_id)
        self.binding = infer_robot_binding(xml_rel_path=xml_rel_path, nu=nu)
        self.nu = int(nu)

    def sample(self, t: float) -> np.ndarray:
        """Sample scenario action vector at simulation time `t`."""

        action = np.zeros(max(0, self.nu), dtype=np.float64)
        if self.binding is None or self.nu <= 0:
            return action

        channel_values: Dict[str, float] = {}
        for col_idx, channel in enumerate(self.scenario.channels):
            channel_values[str(channel)] = float(np.interp(t, self.scenario.times, self.scenario.values[:, col_idx]))

        for binding_channel in self.binding.channel_to_index.keys():
            channel = str(binding_channel)
            if channel in channel_values:
                continue

            lname = channel.lower()
            if lname in {"left_j1", "right_j1", "left_j2", "right_j2"}:
                continue

            source_left = None
            source_right = None
            if lname.endswith("_j1"):
                source_left = channel_values.get("left_j1")
                source_right = channel_values.get("right_j1")
            elif lname.endswith("_j2"):
                source_left = channel_values.get("left_j2")
                source_right = channel_values.get("right_j2")

            if source_left is None and source_right is None:
                continue
            if source_left is not None and source_right is not None:
                channel_values[channel] = -0.5 * (abs(source_left) + abs(source_right))
            elif source_left is not None:
                channel_values[channel] = -abs(float(source_left))
            elif source_right is not None:
                channel_values[channel] = -abs(float(source_right))

        for channel, channel_value in channel_values.items():
            if channel not in self.binding.channel_to_index:
                continue
            act_idx = int(self.binding.channel_to_index[channel])
            if act_idx < 0 or act_idx >= self.nu:
                continue
            action[act_idx] = float(channel_value)

        return action

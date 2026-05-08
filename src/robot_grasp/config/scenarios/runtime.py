"""Scenario playback and robot binding for the runtime loop.

Role in runtime architecture:
    Provide ``ScenarioPlayer`` which interpolates scenario trajectories into
    actuator command vectors, and resolve XML profiles to semantic channel
    mappings via ``infer_robot_binding``.
Key collaborators:
    - ``robot_grasp.config.scenarios.catalog`` (scenario lookup and id resolution)
    - ``robot_grasp.config.scenarios.models`` (RobotBinding, ScenarioDefinition)
    - ``robot_grasp.robotics.robots.profiles`` (lazy binding resolution)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Channel mirroring in ``sample()`` must use negated absolute values for
      symmetry with the scenario convention.
    - Position-trajectory scenarios encode normalized values in ``[-1, 1]`` and
      normalized times in ``[0, 1]``; the runtime rescales by the configured
      ``max_displacement_deg`` (converted to radians) and ``duration_s``.
"""


from __future__ import annotations

import math

import numpy as np

from robot_grasp.config.scenarios.catalog import get_scenario, resolve_scenario_id
from robot_grasp.config.scenarios.models import (
    SCENARIO_KIND_POSITION_TRAJECTORY,
    RobotBinding,
    ScenarioDefinition,
)


class ScenarioPlayer:
    """Interpolate scenario trajectories and emit actuator command vectors."""

    def __init__(self) -> None:
        """Initialise the player with a default ``manual_hold`` scenario and no binding."""
        self.scenario_id = "manual_hold"
        self.scenario: ScenarioDefinition = get_scenario("manual_hold")
        self.binding: RobotBinding | None = None
        self.nu: int = 0
        self._action_buf: np.ndarray | None = None
        self.max_displacement_deg: float = 0.0
        self.duration_s: float = 1.0

    def configure(
        self,
        scenario_id: str,
        nu: int,
        binding: RobotBinding | None = None,
        *,
        xml_rel_path: str = "",
        max_displacement_deg: float = 0.0,
        duration_s: float = 1.0,
    ) -> None:
        """Configure active scenario and actuator binding for current robot XML.

        Args:
            scenario_id: The scenario to activate.
            nu: Number of actuators.
            binding: Pre-resolved robot binding. When provided, ``xml_rel_path``
                is ignored for binding resolution.
            xml_rel_path: Kept for backward callers; binding resolution should
                be done by the caller using
                ``robot_grasp.robotics.robots.profiles.infer_binding_spec``.
            max_displacement_deg: Peak joint displacement applied to position
                trajectory scenarios; ignored for force-target scenarios.
            duration_s: Wall-clock duration of one full position trajectory
                cycle; only used for position trajectory scenarios.
        """

        self.scenario_id = resolve_scenario_id(scenario_id)
        self.scenario = get_scenario(self.scenario_id)
        if binding is not None:
            self.binding = binding
        elif xml_rel_path:
            # Lazy import to keep config/ free from robotics/ at module level.
            from robot_grasp.robotics.robots.profiles import infer_binding_spec

            spec = infer_binding_spec(xml_rel_path=xml_rel_path, nu=nu)
            if spec is not None:
                self.binding = RobotBinding(
                    binding_id=str(spec.binding_id),
                    channel_to_index=dict(spec.channel_to_index),
                )
            else:
                self.binding = None
        else:
            self.binding = None
        self.nu = int(nu)
        self._action_buf: np.ndarray | None = None
        self.max_displacement_deg = float(max_displacement_deg)
        self.duration_s = float(duration_s) if float(duration_s) > 0.0 else 1.0

    def set_position_runtime(self, max_displacement_deg: float, duration_s: float) -> None:
        """Update position trajectory scaling without rebinding the scenario."""

        self.max_displacement_deg = float(max_displacement_deg)
        self.duration_s = float(duration_s) if float(duration_s) > 0.0 else 1.0

    def is_position_trajectory(self) -> bool:
        """Return True when the active scenario is an open-loop position trajectory."""

        return str(getattr(self.scenario, "kind", "")) == SCENARIO_KIND_POSITION_TRAJECTORY

    def sample(self, t: float) -> np.ndarray:
        """Sample scenario action vector at simulation time `t`."""

        buf = self._action_buf
        nu = max(0, self.nu)
        if buf is None or buf.shape[0] != nu:
            buf = np.zeros(nu, dtype=np.float64)
            self._action_buf = buf
        else:
            buf[:] = 0.0
        action = buf
        if self.binding is None or self.nu <= 0:
            return action

        position_trajectory = self.is_position_trajectory()
        if position_trajectory:
            phase = float(t) / max(self.duration_s, 1e-9)
            if phase < 0.0:
                phase = 0.0
            elif phase > 1.0:
                phase = 1.0
            scale = float(self.max_displacement_deg) * math.pi / 180.0
        else:
            phase = float(t)
            scale = 1.0

        channel_values: dict[str, float] = {}
        for col_idx, channel in enumerate(self.scenario.channels):
            raw = float(np.interp(phase, self.scenario.times, self.scenario.values[:, col_idx]))
            if position_trajectory:
                raw *= scale
            channel_values[str(channel)] = raw

        # --- Channel mirroring / fallback logic ---
        # Binding channels that are not directly present in the scenario
        # (e.g. robot-specific finger joints) are derived from canonical
        # left_j1/right_j1 or left_j2/right_j2 channels. Position trajectories
        # use the same fallback so robots whose XML names differ from the
        # canonical channel set still receive the scaled command.
        for binding_channel in self.binding.channel_to_index.keys():
            channel = str(binding_channel)
            if channel in channel_values:
                continue

            lname = channel.lower()
            # Skip canonical channels themselves -- they are already interpolated.
            if lname in {"left_j1", "right_j1", "left_j2", "right_j2"}:
                continue

            # Match the _j1 or _j2 suffix to decide which canonical pair to mirror.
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
            # When both sides are available, average their magnitudes; when only
            # one side is present, use that value directly. The result is negated
            # to follow the grasp-closing sign convention.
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


__all__ = [
    "ScenarioPlayer",
]

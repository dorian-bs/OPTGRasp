"""Regression coverage for open-loop position trajectory scenario playback.

Role in runtime architecture:
    Verifies that ``ScenarioPlayer`` correctly scales normalized JSON keyframes
    by the user-configured ``max_displacement_deg`` and ``duration_s`` for
    position trajectory scenarios.
Key collaborators:
    - ``robot_grasp.config.scenarios.runtime.ScenarioPlayer``
    - ``robot_grasp.config.scenarios.catalog.is_position_trajectory_scenario``
Invariants and safety constraints:
    - Position trajectory scenarios bypass the controller; playback math must
      match ``max_displacement_deg * pi / 180`` peak amplitude exactly.
"""


import math
import unittest

from robot_grasp.config.scenarios import (
    is_position_trajectory_scenario,
    list_scenario_ids,
)
from robot_grasp.config.scenarios.catalog import get_scenario
from robot_grasp.config.scenarios.models import RobotBinding
from robot_grasp.config.scenarios.runtime import ScenarioPlayer


_FINGER_BINDING = RobotBinding(
    binding_id="test_fingers",
    channel_to_index={"left_j1": 0, "left_j2": 1, "right_j1": 2, "right_j2": 3},
)


def _make_player(scenario_id: str, *, duration_s: float, max_deg: float) -> ScenarioPlayer:
    player = ScenarioPlayer()
    player.scenario_id = scenario_id
    player.scenario = get_scenario(scenario_id)
    player.binding = _FINGER_BINDING
    player.nu = 4
    player.set_position_runtime(max_displacement_deg=max_deg, duration_s=duration_s)
    return player


class TestPositionTrajectoryRegistryFlags(unittest.TestCase):
    def test_position_scenarios_present(self):
        ids = list_scenario_ids()
        self.assertIn("position_triangular", ids)
        self.assertIn("position_smoothstep", ids)

    def test_kind_is_position_trajectory(self):
        self.assertTrue(is_position_trajectory_scenario("position_triangular"))
        self.assertTrue(is_position_trajectory_scenario("position_smoothstep"))
        self.assertFalse(is_position_trajectory_scenario("manual_hold"))


class TestTriangularPlayback(unittest.TestCase):
    def test_peak_at_half_duration(self):
        duration = 4.0
        max_deg = 30.0
        player = _make_player("position_triangular", duration_s=duration, max_deg=max_deg)
        action = player.sample(duration / 2.0)
        peak_rad = max_deg * math.pi / 180.0
        self.assertAlmostEqual(action[0], -peak_rad, places=6)  # left_j1
        self.assertAlmostEqual(action[1], -peak_rad, places=6)  # left_j2
        self.assertAlmostEqual(action[2], peak_rad, places=6)   # right_j1
        self.assertAlmostEqual(action[3], peak_rad, places=6)   # right_j2

    def test_endpoints_at_zero(self):
        player = _make_player("position_triangular", duration_s=2.0, max_deg=30.0)
        for t in (0.0, 2.0):
            action = player.sample(t)
            for i in range(4):
                self.assertAlmostEqual(action[i], 0.0, places=6)

    def test_clamped_outside_duration(self):
        player = _make_player("position_triangular", duration_s=2.0, max_deg=30.0)
        action_before = player.sample(-1.0)
        action_after = player.sample(10.0)
        for i in range(4):
            self.assertAlmostEqual(action_before[i], 0.0, places=6)
            self.assertAlmostEqual(action_after[i], 0.0, places=6)


class TestSmoothstepPlayback(unittest.TestCase):
    def test_quarter_duration_matches_smoothstep(self):
        # Smoothstep: s(tau) = 3 tau^2 - 2 tau^3 with tau in [0, 1] for the up-ramp.
        # At t = duration / 4 (tau = 0.5): s = 3*0.25 - 2*0.125 = 0.5
        duration = 4.0
        max_deg = 30.0
        player = _make_player("position_smoothstep", duration_s=duration, max_deg=max_deg)
        action = player.sample(duration / 4.0)
        expected = 0.5 * max_deg * math.pi / 180.0
        self.assertAlmostEqual(action[0], -expected, places=2)
        self.assertAlmostEqual(action[2], expected, places=2)

    def test_peak_at_half_duration(self):
        duration = 4.0
        max_deg = 30.0
        player = _make_player("position_smoothstep", duration_s=duration, max_deg=max_deg)
        action = player.sample(duration / 2.0)
        peak_rad = max_deg * math.pi / 180.0
        self.assertAlmostEqual(action[0], -peak_rad, places=4)
        self.assertAlmostEqual(action[2], peak_rad, places=4)


class TestForceTargetPlaybackUnaffected(unittest.TestCase):
    def test_force_target_ignores_displacement_scaling(self):
        player = ScenarioPlayer()
        player.configure(
            "manual_hold",
            nu=5,
            binding=RobotBinding(
                binding_id="manual",
                channel_to_index={"lift": 0, "left_j1": 1, "left_j2": 2, "right_j1": 3, "right_j2": 4},
            ),
            max_displacement_deg=999.0,
            duration_s=1.0,
        )
        action = player.sample(0.5)
        for v in action:
            self.assertAlmostEqual(float(v), 0.0, places=6)


if __name__ == "__main__":
    unittest.main()

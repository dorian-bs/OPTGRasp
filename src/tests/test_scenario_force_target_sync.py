import threading
import unittest
from types import SimpleNamespace

import numpy as np

import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.runtime.physics.mixins.loop import PhysicsThreadLoopMixin


class _DummyLoop(PhysicsThreadLoopMixin):
    def __init__(self):
        self.sys_time = 0.5
        self.state = SimpleNamespace(
            lock=threading.Lock(),
            control_mode=ui_defaults.DEFAULT_CONTROL_MODE,
            target_force=0.0,
        )
        self.scenario_player = SimpleNamespace(
            scenario_id="lift_cycle",
            scenario=SimpleNamespace(
                target_force_times=np.array([0.0, 1.0], dtype=float),
                target_force_values=np.array([0.2, 1.0], dtype=float),
            ),
        )


class TestScenarioForceTargetSync(unittest.TestCase):
    def test_updates_target_force_for_non_manual_scenario(self):
        loop = _DummyLoop()

        loop._sync_target_force_from_scenario()

        self.assertGreater(loop.state.target_force, 0.0)

    def test_skips_manual_scenario(self):
        loop = _DummyLoop()
        loop.state.target_force = 0.33
        loop.scenario_player.scenario_id = ui_defaults.DEFAULT_SCENARIO_ID

        loop._sync_target_force_from_scenario()

        self.assertAlmostEqual(loop.state.target_force, 0.33)

    def test_skips_non_force_control_mode(self):
        loop = _DummyLoop()
        loop.state.target_force = 0.44
        loop.state.control_mode = "Position"

        loop._sync_target_force_from_scenario()

        self.assertAlmostEqual(loop.state.target_force, 0.44)


if __name__ == "__main__":
    unittest.main()

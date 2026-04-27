"""Regression coverage for the open-loop position trajectory physics bypass.

Role in runtime architecture:
    Verifies that ``PhysicsThread._control_snapshot`` forces ``Position`` mode
    and disables ``controller_override_active`` whenever the active scenario is
    an open-loop position trajectory. This bypasses PID/MPC writes and the
    Position-mode XML override paths so the scenario player drives actuators
    directly.
Key collaborators:
    - ``robot_grasp.ui.runtime.physics.thread.PhysicsThread._control_snapshot``
    - ``robot_grasp.config.scenarios.runtime.ScenarioPlayer.is_position_trajectory``
Invariants and safety constraints:
    - Position-trajectory scenarios MUST result in ``controller_override_active``
      being False so the controller does not write to ``data.ctrl``.
    - Force-target scenarios MUST keep their original ``control_mode``.
"""


import threading
import unittest

from robot_grasp.ui.runtime.physics.thread import PhysicsThread


class _DummyState:
    def __init__(self, target_force: float = 0.0):
        self.lock = threading.Lock()
        self.target_force = float(target_force)


class _DummyPlayer:
    def __init__(self, *, position: bool):
        self._position = bool(position)

    def is_position_trajectory(self) -> bool:
        return self._position


class TestPositionScenarioPhysicsBypass(unittest.TestCase):
    def _instance(self, *, position: bool, target_force: float = 1.5) -> PhysicsThread:
        instance = PhysicsThread.__new__(PhysicsThread)
        instance.state = _DummyState(target_force=target_force)
        instance.scenario_player = _DummyPlayer(position=position)
        return instance

    def test_position_scenario_forces_position_mode_and_disables_override(self):
        thread = self._instance(position=True)
        target, control_mode, xml_values, override_active = thread._control_snapshot(
            {"control_mode": "Force", "target_force": 5.0, "xml_control_values": {}}
        )
        self.assertEqual(control_mode, "Position")
        self.assertFalse(override_active)
        self.assertEqual(target, 0.0)
        self.assertEqual(xml_values, {})

    def test_force_scenario_preserves_control_mode_and_override(self):
        thread = self._instance(position=False, target_force=2.0)
        target, control_mode, _, override_active = thread._control_snapshot(
            {"control_mode": "Force", "target_force": 5.0, "xml_control_values": {}}
        )
        self.assertEqual(control_mode, "Force")
        self.assertTrue(override_active)
        self.assertEqual(target, 2.0)


if __name__ == "__main__":
    unittest.main()

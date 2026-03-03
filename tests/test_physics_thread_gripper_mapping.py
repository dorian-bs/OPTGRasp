import unittest
from types import SimpleNamespace

import numpy as np

from opt_grasp.ui.runtime.physics_thread import PhysicsThread
from opt_grasp.ui.runtime.shared_state import SharedState


class TestPhysicsThreadGripperMapping(unittest.TestCase):
    def _build_thread(self, out_limit=1.0):
        state = SharedState()
        state.out_limit = float(out_limit)
        worker = PhysicsThread(state)
        worker.gripper_actuator_idx = 0
        return worker

    def test_unlimited_actuator_passthroughs_force_command(self):
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                actuator_ctrllimited=np.array([0], dtype=np.int32),
                actuator_ctrlrange=np.array([[0.0, 0.0]], dtype=np.float64),
            )
        )

        mapped = worker._map_gripper_command_to_ctrl(1.75)
        self.assertAlmostEqual(mapped, 1.75)

    def test_limited_actuator_maps_from_normalized_command(self):
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                actuator_ctrllimited=np.array([1], dtype=np.int32),
                actuator_ctrlrange=np.array([[-2.0, 2.0]], dtype=np.float64),
            )
        )

        mapped = worker._map_gripper_command_to_ctrl(0.5)
        self.assertAlmostEqual(mapped, 1.0)

    def test_direct_force_mode_bypasses_controller_updates(self):
        worker = self._build_thread(out_limit=1.0)

        class _NoCallController:
            def update(self, *args, **kwargs):
                raise AssertionError("controller update should not be called in Direct mode")

        worker.ctrl_left = _NoCallController()
        worker.ctrl_right = _NoCallController()
        worker.gripper_force_sign = 1.0

        u_l, u_r = worker._compute_gripper_commands(
            control_cfg={
                "target_force": 1.6,
                "control_type": "PID",
                "control_mode": "Force",
                "force_command_mode": "Direct",
                "position_target": 0.0,
                "position_target_left": 0.0,
                "position_target_right": 0.0,
                "finger_target_mode": "shared",
            },
            f_l=0.2,
            f_r=0.3,
        )

        self.assertAlmostEqual(u_l, 1.6)
        self.assertAlmostEqual(u_r, 1.6)


if __name__ == "__main__":
    unittest.main()

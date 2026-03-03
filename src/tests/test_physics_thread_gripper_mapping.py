import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from robot_grasp.control.topology import MultiActuatorTopology
from robot_grasp.ui.runtime.physics_thread import PhysicsThread
from robot_grasp.ui.runtime.shared_state import SharedState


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

        worker.ctrl = _NoCallController()
        worker.gripper_force_sign = 1.0

        grip_cmd = worker._compute_gripper_commands(
            control_cfg={
                "target_force": 1.6,
                "control_type": "PID",
                "control_mode": "Force",
                "force_command_mode": "Direct",
                "position_target": 0.0,
            },
            measured_force=0.25,
        )

        self.assertAlmostEqual(grip_cmd, 1.6)

    def test_multi_topology_weights_are_applied_per_finger(self):
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(model=SimpleNamespace())
        worker.gripper_topology = MultiActuatorTopology(
            actuator_indices=[1, 2, 3, 4, 5, 6, 7, 8],
            actuator_dirs=[-1.0, -1.0, -1.0, -1.0, 1.0, 1.0, -1.0, -1.0],
        )

        name_map = {
            1: "cmd_left_j1",
            2: "cmd_left_j2",
            3: "cmd_front_j1",
            4: "cmd_front_j2",
            5: "cmd_right_j1",
            6: "cmd_right_j2",
            7: "cmd_back_j1",
            8: "cmd_back_j2",
        }

        with mock.patch(
            "robot_grasp.ui.runtime.physics_thread.mujoco.mj_id2name",
            side_effect=lambda _model, _obj, idx: name_map.get(int(idx), ""),
        ):
            offsets = worker._topology_joint_offsets(
                1.0,
                {"prox_weight": 0.4, "dist_weight": 0.6},
            )

        self.assertAlmostEqual(offsets[1], -0.4)
        self.assertAlmostEqual(offsets[2], -0.6)
        self.assertAlmostEqual(offsets[3], -0.4)
        self.assertAlmostEqual(offsets[4], -0.6)
        self.assertAlmostEqual(offsets[5], 0.4)
        self.assertAlmostEqual(offsets[6], 0.6)
        self.assertAlmostEqual(offsets[7], -0.4)
        self.assertAlmostEqual(offsets[8], -0.6)

    def test_torque_scalar_uses_signed_dominant_component_for_3d_torque(self):
        obs = {
            "torque_front_j1": np.array([0.7, 0.0, 0.0], dtype=np.float64),
            "torque_back_j1": np.array([0.0, 0.0, -0.8], dtype=np.float64),
        }
        self.assertAlmostEqual(PhysicsThread._torque_scalar(obs, "torque_front_j1"), 0.7)
        self.assertAlmostEqual(PhysicsThread._torque_scalar(obs, "torque_back_j1"), -0.8)

    def test_aggregate_tactile_force_multi_finger_penalizes_imbalance(self):
        # With four channels where two fingers are weak, the aggregate should
        # stay below mean so force-mode continues closing until weaker channels engage.
        values = [1.0, 1.0, 0.2, 0.2]
        agg = PhysicsThread._aggregate_tactile_force(values)
        self.assertLess(agg, float(np.mean(values)))
        self.assertGreater(agg, float(min(values)))

    def test_group_force_balance_scales_boost_weaker_groups(self):
        worker = self._build_thread(out_limit=1.0)
        worker._latest_tactile_force_map = {
            "tactile_left_tip": 1.0,
            "tactile_right_tip": 1.0,
            "tactile_front_tip": 0.2,
            "tactile_back_tip": 0.2,
        }
        scales = worker._group_force_balance_scales(
            ["left", "front", "right", "back"],
            balance_gain=0.6,
        )
        self.assertGreater(scales["front"], scales["left"])
        self.assertGreater(scales["back"], scales["right"])
        self.assertGreater(scales["front"], 1.0)
        self.assertLess(scales["left"], 1.0)


if __name__ == "__main__":
    unittest.main()

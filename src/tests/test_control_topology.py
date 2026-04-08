"""Control topology inference coverage for gripper actuator grouping and direction mapping.

Role in runtime architecture:
    Verifies deterministic behavior of gripper topology inference used by
    runtime force-control loops to map force intents onto actuator commands.
Key collaborators:
    - ``robot_grasp.robotics.control.inference.topology``
    - ``robot_grasp.config.xml.parser`` (mocked for XML custom numerics)
Invariants and safety constraints:
    - Topology inference must produce bounded, deterministic results for fixed
      model and XML inputs.
    - Tests mock MuJoCo model objects to avoid requiring real model files.
"""

import unittest
from unittest import mock

from robot_grasp.robotics.control.inference.topology import (
    BilateralTopology,
    MultiActuatorTopology,
    SingleActuatorTopology,
    _gripper_like_indices,
    _infer_generic_direction,
    _name_rank,
    infer_gripper_topology,
)


class TestNameRank(unittest.TestCase):
    """Validate actuator name ranking for proximal-to-distal ordering."""

    def test_proximal_keywords_rank_first(self):
        """Rank 'j1', 'prox', 'base' as lowest (first) priority."""
        rank_j1, _ = _name_rank("left_j1")
        rank_j2, _ = _name_rank("left_j2")
        self.assertLess(rank_j1, rank_j2)

    def test_distal_keywords_rank_second(self):
        """Rank 'j2', 'dist', 'tip' as second priority."""
        rank_dist, _ = _name_rank("left_dist")
        rank_generic, _ = _name_rank("left_motor")
        self.assertLess(rank_dist, rank_generic)

    def test_unknown_name_ranks_last(self):
        """Rank names without known tokens as generic (last)."""
        rank, _ = _name_rank("unknown_actuator")
        self.assertEqual(rank, 2)

    def test_base_keyword(self):
        """Rank 'base' as proximal (first priority)."""
        rank, _ = _name_rank("right_base")
        self.assertEqual(rank, 0)

    def test_tip_keyword(self):
        """Rank 'tip' as distal (second priority)."""
        rank, _ = _name_rank("left_tip")
        self.assertEqual(rank, 1)


class TestGripperLikeIndices(unittest.TestCase):
    """Validate gripper-like actuator index filtering by name tokens."""

    def test_finds_finger_tokens(self):
        """Identify actuators with 'finger' in their names."""
        names = ["lift", "left_finger", "right_finger"]
        result = _gripper_like_indices(names, excluded=[])
        self.assertIn(1, result)
        self.assertIn(2, result)
        self.assertNotIn(0, result)

    def test_excludes_specified_indices(self):
        """Exclude actuators at specified indices."""
        names = ["left_finger", "right_finger", "grip_motor"]
        result = _gripper_like_indices(names, excluded=[0])
        self.assertNotIn(0, result)
        self.assertIn(1, result)
        self.assertIn(2, result)

    def test_custom_tokens(self):
        """Use custom gripper tokens for filtering."""
        names = ["lift_motor", "pinch_actuator"]
        result = _gripper_like_indices(names, excluded=[], gripper_tokens=["pinch"])
        self.assertEqual(result, [1])

    def test_no_matches(self):
        """Return empty list when no actuator names match gripper tokens."""
        names = ["lift_motor", "rotate_motor"]
        result = _gripper_like_indices(names, excluded=[])
        self.assertEqual(result, [])

    def test_j1_j2_tokens(self):
        """Identify actuators with joint index tokens j1/j2."""
        names = ["left_j1", "left_j2", "lift_motor"]
        result = _gripper_like_indices(names, excluded=[])
        self.assertIn(0, result)
        self.assertIn(1, result)
        self.assertNotIn(2, result)


class TestInferGenericDirection(unittest.TestCase):
    """Validate generic actuator direction inference from name tokens."""

    def test_left_name_gets_left_sign(self):
        """Return left_sign for actuator with 'left' in name."""
        self.assertEqual(_infer_generic_direction("left_finger", -1.0, 1.0, 0.5), -1.0)

    def test_right_name_gets_right_sign(self):
        """Return right_sign for actuator with 'right' in name."""
        self.assertEqual(_infer_generic_direction("right_finger", -1.0, 1.0, 0.5), 1.0)

    def test_l_prefix_gets_left_sign(self):
        """Return left_sign for actuator starting with 'l_'."""
        self.assertEqual(_infer_generic_direction("l_j1", -1.0, 1.0, 0.5), -1.0)

    def test_r_prefix_gets_right_sign(self):
        """Return right_sign for actuator starting with 'r_'."""
        self.assertEqual(_infer_generic_direction("r_j2", -1.0, 1.0, 0.5), 1.0)

    def test_generic_name_gets_generic_sign(self):
        """Return generic_sign for actuator without side indicator."""
        self.assertEqual(_infer_generic_direction("grip_motor", -1.0, 1.0, 0.5), 0.5)

    def test_none_name(self):
        """Return generic_sign for None actuator name."""
        self.assertEqual(_infer_generic_direction(None, -1.0, 1.0, 0.5), 0.5)


def _make_mock_model(actuator_names: list[str]) -> mock.MagicMock:
    """Build a mock MuJoCo model with named actuators."""
    model = mock.MagicMock()
    model.nu = len(actuator_names)

    def _id2name(model_arg, obj_type, idx):
        if 0 <= idx < len(actuator_names):
            return actuator_names[idx]
        return None

    return model, _id2name


class TestInferGripperTopology(unittest.TestCase):
    """Validate gripper topology inference from mocked MuJoCo models."""

    def _patch_and_infer(self, actuator_names, xml_numerics=None, **kwargs):
        """Run infer_gripper_topology with mocked model and XML parser."""
        model, id2name_fn = _make_mock_model(actuator_names)

        with mock.patch(
            "robot_grasp.robotics.control.inference.topology.mujoco"
        ) as mock_mujoco, mock.patch(
            "robot_grasp.robotics.control.inference.topology.read_custom_numeric",
            return_value=None,
        ):
            mock_mujoco.mj_id2name = id2name_fn
            mock_mujoco.mjtObj.mjOBJ_ACTUATOR = 2

            return infer_gripper_topology(model, "dummy.xml", **kwargs)

    def test_bilateral_from_left_right_names(self):
        """Infer BilateralTopology when left and right actuator names exist."""
        result = self._patch_and_infer(["left_finger", "right_finger"])
        self.assertIsInstance(result, BilateralTopology)
        self.assertEqual(len(result.left_indices), 1)
        self.assertEqual(len(result.right_indices), 1)

    def test_bilateral_preserves_left_right_indices(self):
        """Verify left and right index lists contain correct actuator indices."""
        result = self._patch_and_infer(["left_j1", "left_j2", "right_j1", "right_j2"])
        self.assertIsInstance(result, BilateralTopology)
        self.assertEqual(sorted(result.left_indices), [0, 1])
        self.assertEqual(sorted(result.right_indices), [2, 3])

    def test_single_actuator_model(self):
        """Infer SingleActuatorTopology for a model with exactly one actuator."""
        result = self._patch_and_infer(["grip_motor"])
        self.assertIsInstance(result, SingleActuatorTopology)
        self.assertEqual(result.gripper_index, 0)

    def test_multi_actuator_without_sides(self):
        """Infer MultiActuatorTopology for gripper-like names without left/right."""
        result = self._patch_and_infer(["finger_j1", "finger_j2"])
        self.assertIsInstance(result, MultiActuatorTopology)
        self.assertEqual(len(result.actuator_indices), 2)

    def test_lift_actuator_excluded(self):
        """Exclude lift actuator from topology when its index is specified."""
        result = self._patch_and_infer(
            ["lift_motor", "left_finger", "right_finger"],
            lift_actuator_idx=0,
        )
        self.assertIsInstance(result, BilateralTopology)
        self.assertNotIn(0, result.left_indices)
        self.assertNotIn(0, result.right_indices)

    def test_fallback_gripper_idx(self):
        """Use fallback_gripper_idx when no gripper-like names are found."""
        result = self._patch_and_infer(
            ["motor_a", "motor_b"],
            fallback_gripper_idx=1,
        )
        self.assertIsInstance(result, SingleActuatorTopology)
        self.assertEqual(result.gripper_index, 1)

    def test_none_model_nu(self):
        """Return None when model has no nu attribute."""
        model = mock.MagicMock()
        model.nu = mock.PropertyMock(side_effect=AttributeError)
        del model.nu

        with mock.patch(
            "robot_grasp.robotics.control.inference.topology.read_custom_numeric",
            return_value=None,
        ):
            result = infer_gripper_topology(model, "dummy.xml")

        self.assertIsNone(result)

    def test_no_actuators_returns_none(self):
        """Return None when model has zero actuators and no fallback."""
        model = mock.MagicMock()
        model.nu = 0

        with mock.patch(
            "robot_grasp.robotics.control.inference.topology.mujoco"
        ) as mock_mujoco, mock.patch(
            "robot_grasp.robotics.control.inference.topology.read_custom_numeric",
            return_value=None,
        ):
            result = infer_gripper_topology(model, "dummy.xml")

        self.assertIsNone(result)


class TestBilateralTopologyDataclass(unittest.TestCase):
    """Validate BilateralTopology frozen dataclass behavior."""

    def test_frozen_immutability(self):
        """Verify BilateralTopology instances are frozen (immutable)."""
        topo = BilateralTopology(
            left_indices=[0], right_indices=[1],
            left_dirs=[-1.0], right_dirs=[1.0],
        )
        with self.assertRaises(AttributeError):
            topo.left_indices = [2]

    def test_fields_accessible(self):
        """Verify all fields are accessible after construction."""
        topo = BilateralTopology(
            left_indices=[0, 1], right_indices=[2, 3],
            left_dirs=[-1.0, -1.0], right_dirs=[1.0, 1.0],
        )
        self.assertEqual(topo.left_indices, [0, 1])
        self.assertEqual(topo.right_dirs, [1.0, 1.0])


class TestSingleActuatorTopologyDataclass(unittest.TestCase):
    """Validate SingleActuatorTopology frozen dataclass behavior."""

    def test_gripper_index_stored(self):
        """Verify gripper_index is stored correctly."""
        topo = SingleActuatorTopology(gripper_index=5)
        self.assertEqual(topo.gripper_index, 5)


class TestMultiActuatorTopologyDataclass(unittest.TestCase):
    """Validate MultiActuatorTopology frozen dataclass behavior."""

    def test_fields_stored(self):
        """Verify actuator_indices and actuator_dirs are stored correctly."""
        topo = MultiActuatorTopology(
            actuator_indices=[1, 3], actuator_dirs=[-1.0, 1.0],
        )
        self.assertEqual(topo.actuator_indices, [1, 3])
        self.assertEqual(topo.actuator_dirs, [-1.0, 1.0])


if __name__ == "__main__":
    unittest.main()

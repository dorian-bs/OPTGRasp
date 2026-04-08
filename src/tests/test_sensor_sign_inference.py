"""Regression and contract coverage for tests.test_sensor_sign_inference.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.sensing.sign_inference`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
from unittest import mock

import robot_grasp.robotics.sensing.sign_inference as sign_inference


class TestSensorSignInference(unittest.TestCase):
    """Validate force sign inference and custom XML override handling for sensor channels."""
    def test_torque_right_channels_are_not_auto_inverted_by_default(self):
        """Validate torque right channels are not auto inverted by default."""
        sensor_names = [
            "torque_left_j1",
            "torque_right_j1",
            "torque_right_j2",
            "torque_back_j1",
            "tactile_left_tip",
        ]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["torque_left_j1"], 1.0)
        self.assertEqual(signs["torque_right_j1"], 1.0)
        self.assertEqual(signs["torque_right_j2"], 1.0)
        self.assertEqual(signs["torque_back_j1"], 1.0)
        self.assertEqual(signs["tactile_left_tip"], 1.0)

    def test_tendon_back_channel_is_not_auto_inverted_by_default(self):
        """Validate tendon back channel is not auto inverted by default."""
        sensor_names = ["tendon_front_j1", "tendon_back_j1"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["tendon_front_j1"], 1.0)
        self.assertEqual(signs["tendon_back_j1"], 1.0)

    def test_per_sensor_override_keeps_explicit_torque_sign(self):
        """Validate per sensor override keeps explicit torque sign."""
        sensor_names = ["torque_right_j1"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={"sensor_sign_torque_right_j1": 1.0},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["torque_right_j1"], 1.0)

    def test_global_sensor_force_sign_negative_propagates(self):
        """Propagate global negative sensor_force_sign to all channels."""
        sensor_names = ["generic_sensor_a", "generic_sensor_b"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={"sensor_force_sign": -1.0},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["generic_sensor_a"], -1.0)
        self.assertEqual(signs["generic_sensor_b"], -1.0)

    def test_tactile_sign_override_only_affects_tactile_channels(self):
        """Apply tactile_force_sign override only to tactile and touch sensors."""
        sensor_names = ["tactile_left_tip", "torque_left_j1", "touch_right_tip"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={"tactile_force_sign": -1.0},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["tactile_left_tip"], -1.0)
        self.assertEqual(signs["touch_right_tip"], -1.0)
        self.assertEqual(signs["torque_left_j1"], 1.0)

    def test_tendon_force_sign_override(self):
        """Apply tendon_force_sign override to tendon-prefixed channels."""
        sensor_names = ["tendon_left_j1", "generic_sensor"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={"tendon_force_sign": -1.0},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["tendon_left_j1"], -1.0)
        self.assertEqual(signs["generic_sensor"], 1.0)

    def test_per_channel_override_takes_precedence_over_modality(self):
        """Verify per-channel override beats modality-level sign."""
        sensor_names = ["tactile_left_tip"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={
                "tactile_force_sign": -1.0,
                "sensor_sign_tactile_left_tip": 1.0,
            },
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["tactile_left_tip"], 1.0)

    def test_empty_sensor_names_returns_tactile_key_only(self):
        """Return sign map with only __tactile__ key for empty sensor list."""
        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", [], default_sign=1.0)

        self.assertIn("__tactile__", signs)
        self.assertEqual(len(signs), 1)

    def test_xml_root_none_uses_defaults(self):
        """Fall back to default sign when XML root is None."""
        sensor_names = ["tactile_left_tip"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=None):
            signs = sign_inference.infer_sensor_force_signs("missing.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["tactile_left_tip"], 1.0)

    def test_negative_default_sign_propagates(self):
        """Propagate negative default_sign when no XML overrides are present."""
        sensor_names = ["generic_sensor"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=None):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=-1.0)

        self.assertEqual(signs["generic_sensor"], -1.0)

    def test_tactile_key_always_present(self):
        """Verify __tactile__ sentinel key is always in the sign map."""
        sensor_names = ["torque_j1"]

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=object()), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={},
        ):
            signs = sign_inference.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertIn("__tactile__", signs)


class TestInferGripperForceSign(unittest.TestCase):
    """Validate gripper force sign inference from XML custom numerics and geometry."""

    def test_xml_root_none_returns_positive(self):
        """Return +1.0 when XML root is None."""
        with mock.patch.object(sign_inference, "parse_xml_root", return_value=None):
            result = sign_inference.infer_gripper_force_sign("missing.xml")
        self.assertEqual(result, 1.0)

    def test_explicit_negative_gripper_force_sign(self):
        """Return -1.0 when gripper_force_sign custom numeric is negative."""
        mock_root = mock.MagicMock()
        mock_root.find.return_value = None

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=mock_root), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={"gripper_force_sign": -1.0},
        ):
            result = sign_inference.infer_gripper_force_sign("dummy.xml")

        self.assertEqual(result, -1.0)

    def test_explicit_positive_force_sign(self):
        """Return +1.0 when force_sign custom numeric is positive."""
        mock_root = mock.MagicMock()
        mock_root.find.return_value = None

        with mock.patch.object(sign_inference, "parse_xml_root", return_value=mock_root), mock.patch.object(
            sign_inference,
            "read_custom_numerics",
            return_value={"force_sign": 1.0},
        ):
            result = sign_inference.infer_gripper_force_sign("dummy.xml")

        self.assertEqual(result, 1.0)


if __name__ == "__main__":
    unittest.main()

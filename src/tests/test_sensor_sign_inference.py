import unittest
from unittest import mock

import robot_grasp.config.scenarios as scenarios
from robot_grasp.config.scenarios import runtime as scenario_runtime


class TestSensorSignInference(unittest.TestCase):
    def test_torque_right_channels_are_not_auto_inverted_by_default(self):
        sensor_names = [
            "torque_left_j1",
            "torque_right_j1",
            "torque_right_j2",
            "torque_back_j1",
            "tactile_left_tip",
        ]

        with mock.patch.object(scenario_runtime, "parse_xml_root", return_value=object()), mock.patch.object(
            scenario_runtime,
            "read_custom_numerics",
            return_value={},
        ):
            signs = scenarios.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["torque_left_j1"], 1.0)
        self.assertEqual(signs["torque_right_j1"], 1.0)
        self.assertEqual(signs["torque_right_j2"], 1.0)
        self.assertEqual(signs["torque_back_j1"], 1.0)
        self.assertEqual(signs["tactile_left_tip"], 1.0)

    def test_tendon_back_channel_is_not_auto_inverted_by_default(self):
        sensor_names = ["tendon_front_j1", "tendon_back_j1"]

        with mock.patch.object(scenario_runtime, "parse_xml_root", return_value=object()), mock.patch.object(
            scenario_runtime,
            "read_custom_numerics",
            return_value={},
        ):
            signs = scenarios.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["tendon_front_j1"], 1.0)
        self.assertEqual(signs["tendon_back_j1"], 1.0)

    def test_per_sensor_override_keeps_explicit_torque_sign(self):
        sensor_names = ["torque_right_j1"]

        with mock.patch.object(scenario_runtime, "parse_xml_root", return_value=object()), mock.patch.object(
            scenario_runtime,
            "read_custom_numerics",
            return_value={"sensor_sign_torque_right_j1": 1.0},
        ):
            signs = scenarios.infer_sensor_force_signs("dummy.xml", sensor_names, default_sign=1.0)

        self.assertEqual(signs["torque_right_j1"], 1.0)


if __name__ == "__main__":
    unittest.main()

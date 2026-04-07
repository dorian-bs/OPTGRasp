"""Regression and contract coverage for tests.test_sensor_sign_inference.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.config.scenarios`
    - `robot_grasp.config.scenarios.runtime`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
from unittest import mock

import robot_grasp.config.scenarios as scenarios
from robot_grasp.config.scenarios import runtime as scenario_runtime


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
        """Validate tendon back channel is not auto inverted by default."""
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
        """Validate per sensor override keeps explicit torque sign."""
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

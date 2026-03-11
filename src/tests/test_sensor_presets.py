import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.config.system.paths import DATA_DIR
from robot_grasp.robotics.sensing.presets import (
    auto_sensor_overrides_for_xml,
    recommended_model_for_sensor,
    sensor_preset_for_model,
)
from robot_grasp.robotics.sensing.utils import list_sensor_model_options


class TestSensorPresets(unittest.TestCase):
    def test_model_options_include_electrical_ids(self):
        options = list_sensor_model_options(DATA_DIR)
        self.assertIn("A1_electrical_surface", options)
        self.assertIn("F1_electrical_bridge", options)
        self.assertIn("R1_electrical_quadrant", options)

    def test_electrical_preset_contains_geometry_and_circuit(self):
        cfg = sensor_preset_for_model("A1_electrical_surface", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "A1_electrical_surface")
        self.assertEqual(cfg.get("processor"), "electrical_capacitive")
        self.assertIn("geometry", cfg)
        self.assertIn("electrical", cfg)

    def test_ac_family_preset_contains_ac_block(self):
        cfg = sensor_preset_for_model("G1_normal", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "G1_normal")
        self.assertEqual(cfg.get("processor"), "ac")
        self.assertIn("ac", cfg)
        self.assertTrue(bool(cfg.get("enable_deformation", False)))

    def test_dc_family_preset_omits_ac_block(self):
        cfg = sensor_preset_for_model("N1_normal", sensor_name="tactile_right_tip")
        self.assertEqual(cfg.get("model"), "N1_normal")
        self.assertEqual(cfg.get("processor"), "auto")
        self.assertNotIn("ac", cfg)

    def test_recommended_model_returns_valid_model_ids(self):
        profile = SimpleNamespace(profile_id="pincer_three_finger")
        with mock.patch("robot_grasp.robotics.sensing.presets.resolve_robot_profile", return_value=profile):
            left = recommended_model_for_sensor("pincer/any.xml", "tactile_left_tip", fallback_index=0, total=3)
            middle = recommended_model_for_sensor("pincer/any.xml", "tactile_middle_tip", fallback_index=1, total=3)
            right = recommended_model_for_sensor("pincer/any.xml", "tactile_right_tip", fallback_index=2, total=3)

        for model_name in (left, middle, right):
            self.assertIsInstance(model_name, str)
            self.assertTrue(model_name.strip())
            cfg = sensor_preset_for_model(model_name)
            self.assertEqual(str(cfg.get("model", "")).strip(), model_name)

    def test_auto_overrides_are_consistent_with_recommendations(self):
        layout = SimpleNamespace(
            tactile_channels=["tactile_left_tip", "tactile_right_tip"],
            torque_left=[],
            torque_right=[],
            torque_channels=[],
        )
        profile = SimpleNamespace(profile_id="pincer")

        with mock.patch("robot_grasp.robotics.sensing.presets.infer_sensor_layout", return_value=layout), mock.patch(
            "robot_grasp.robotics.sensing.presets.resolve_robot_profile", return_value=profile
        ):
            overrides = auto_sensor_overrides_for_xml(
                xml_rel_path="pincer/pincer_hanging.xml",
                available_sensors=["tactile_left_tip", "tactile_right_tip"],
            )

            expected_left = recommended_model_for_sensor(
                xml_rel_path="pincer/pincer_hanging.xml",
                sensor_name="tactile_left_tip",
                fallback_index=0,
                total=2,
            )
            expected_right = recommended_model_for_sensor(
                xml_rel_path="pincer/pincer_hanging.xml",
                sensor_name="tactile_right_tip",
                fallback_index=1,
                total=2,
            )

        self.assertIn("tactile_left_tip", overrides)
        self.assertIn("tactile_right_tip", overrides)

        self.assertEqual(str(overrides["tactile_left_tip"].get("model", "")).strip(), expected_left)
        self.assertEqual(str(overrides["tactile_right_tip"].get("model", "")).strip(), expected_right)
        self.assertEqual(int(overrides["tactile_left_tip"].get("channel", -1)), 0)
        self.assertGreaterEqual(int(overrides["tactile_right_tip"].get("channel", -1)), 0)


if __name__ == "__main__":
    unittest.main()

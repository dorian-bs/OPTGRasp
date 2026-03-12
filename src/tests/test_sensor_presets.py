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
    def test_model_options_include_phase1_families(self):
        options = list_sensor_model_options(DATA_DIR)
        self.assertIn("ideal", options)
        self.assertIn("P1_normal", options)
        self.assertIn("N1_normal", options)
        self.assertIn("A2_normal", options)

    def test_sensor_preset_returns_phase1_n1_defaults(self):
        cfg = sensor_preset_for_model("N1_normal", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "N1_normal")
        self.assertEqual(cfg.get("processor"), "analytical")
        self.assertEqual(int(cfg.get("channel", -1)), 0)
        self.assertTrue(bool(cfg.get("enable_physics", False)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))
        self.assertIn("analytical", cfg)

    def test_sensor_preset_returns_phase1_a2_defaults(self):
        cfg = sensor_preset_for_model("A2_normal", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "A2_normal")
        self.assertEqual(cfg.get("processor"), "surrogate")
        self.assertIn("surrogate", cfg)

    def test_recommended_model_is_n1_for_tactile(self):
        self.assertEqual(
            recommended_model_for_sensor("pincer/any.xml", "tactile_left_tip", fallback_index=0, total=2),
            "N1_normal",
        )

    def test_auto_overrides_map_tactile_channels_to_n1(self):
        layout = SimpleNamespace(
            tactile_channels=["tactile_left_tip", "tactile_right_tip"],
            torque_left=[],
            torque_right=[],
            torque_channels=[],
        )

        with mock.patch("robot_grasp.robotics.sensing.presets.infer_sensor_layout", return_value=layout):
            overrides = auto_sensor_overrides_for_xml(
                xml_rel_path="pincer/pincer_hanging.xml",
                available_sensors=["tactile_left_tip", "tactile_right_tip"],
            )

        self.assertIn("tactile_left_tip", overrides)
        self.assertIn("tactile_right_tip", overrides)
        self.assertEqual(str(overrides["tactile_left_tip"].get("model")), "N1_normal")
        self.assertEqual(str(overrides["tactile_right_tip"].get("model")), "N1_normal")


if __name__ == "__main__":
    unittest.main()

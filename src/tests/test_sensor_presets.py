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
    def test_model_options_only_include_ideal(self):
        options = list_sensor_model_options(DATA_DIR)
        self.assertEqual(options, ["ideal"])

    def test_sensor_preset_always_returns_ideal(self):
        cfg = sensor_preset_for_model("N1_normal", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "ideal")
        self.assertEqual(cfg.get("processor"), "ideal")
        self.assertEqual(int(cfg.get("channel", -1)), 0)
        self.assertFalse(bool(cfg.get("enable_physics", True)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))

    def test_recommended_model_is_ideal(self):
        self.assertEqual(
            recommended_model_for_sensor("pincer/any.xml", "tactile_left_tip", fallback_index=0, total=2),
            "ideal",
        )

    def test_auto_overrides_map_tactile_channels_to_ideal(self):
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
        self.assertEqual(str(overrides["tactile_left_tip"].get("model")), "ideal")
        self.assertEqual(str(overrides["tactile_right_tip"].get("model")), "ideal")


if __name__ == "__main__":
    unittest.main()

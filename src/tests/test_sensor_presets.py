import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.sensing.presets import (
    auto_sensor_overrides_for_xml,
    recommended_model_for_sensor,
    sensor_preset_for_model,
)


class TestSensorPresets(unittest.TestCase):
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

    def test_recommended_model_uses_profile_and_role(self):
        profile = SimpleNamespace(profile_id="pincer_three_finger")
        with mock.patch("robot_grasp.sensing.presets.resolve_robot_profile", return_value=profile):
            left = recommended_model_for_sensor("pincer/any.xml", "tactile_left_tip", fallback_index=0, total=3)
            middle = recommended_model_for_sensor("pincer/any.xml", "tactile_middle_tip", fallback_index=1, total=3)
            right = recommended_model_for_sensor("pincer/any.xml", "tactile_right_tip", fallback_index=2, total=3)

        self.assertEqual(left, "A2_normal")
        self.assertEqual(middle, "N1_normal")
        self.assertEqual(right, "Z1_normal")

    def test_auto_overrides_builds_expected_channels(self):
        layout = SimpleNamespace(
            tactile_channels=["tactile_left_tip", "tactile_right_tip"],
            torque_left=[],
            torque_right=[],
            torque_channels=[],
        )
        profile = SimpleNamespace(profile_id="pincer")

        with mock.patch("robot_grasp.sensing.presets.infer_sensor_layout", return_value=layout), mock.patch(
            "robot_grasp.sensing.presets.resolve_robot_profile", return_value=profile
        ):
            overrides = auto_sensor_overrides_for_xml(
                xml_rel_path="pincer/pincer_hanging.xml",
                available_sensors=["tactile_left_tip", "tactile_right_tip"],
            )

        self.assertIn("tactile_left_tip", overrides)
        self.assertIn("tactile_right_tip", overrides)
        self.assertEqual(overrides["tactile_left_tip"].get("model"), "G1_normal")
        self.assertEqual(overrides["tactile_right_tip"].get("model"), "Z1_normal")
        self.assertEqual(int(overrides["tactile_left_tip"].get("channel", -1)), 0)


if __name__ == "__main__":
    unittest.main()

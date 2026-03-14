import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.presets import (
    auto_sensor_overrides_for_xml,
    recommended_model_for_sensor,
    sensor_preset_for_model,
)
from robot_grasp.robotics.sensing.utils import list_sensor_model_options


class TestSensorPresets(unittest.TestCase):
    def test_shared_model_name_helpers(self):
        self.assertEqual(sensor_defaults.sensor_model_stem("sensor_N1.mat"), "N1")
        self.assertEqual(sensor_defaults.sensor_model_stem("models/sensor_A2.npz"), "A2")
        self.assertEqual(sensor_defaults.infer_sensor_family("ideal"), "IDEAL")
        self.assertEqual(sensor_defaults.infer_sensor_family("N1_variant"), "N1")

        self.assertEqual(sensor_defaults.canonical_sensor_model_name("sensor_P1.xml"), "P1")
        self.assertEqual(sensor_defaults.canonical_sensor_model_name("N1_straight"), "N1_straight")
        self.assertEqual(sensor_defaults.canonical_sensor_model_name(""), "ideal")

        self.assertEqual(sensor_defaults.default_processor_for_model("ideal"), "ideal")
        self.assertEqual(sensor_defaults.default_processor_for_model("N1"), "analytical")
        self.assertEqual(sensor_defaults.default_processor_for_model("N1_straight"), "auto")

        self.assertEqual(sensor_defaults.canonical_tip_contact_profile("soft"), "soft_biomimetic")
        self.assertEqual(sensor_defaults.canonical_tip_contact_profile("human-touch"), "human_touch")
        self.assertEqual(
            sensor_defaults.default_tip_contact_profile_for_family("N1"),
            sensor_defaults.TIP_CONTACT_PROFILE_FORCE_TRACKING,
        )
        self.assertEqual(sensor_defaults.canonical_tip_material_profile("p1"), "passive_structural")
        self.assertEqual(sensor_defaults.canonical_tip_material_profile("human-touch"), "human_touch")
        self.assertEqual(
            sensor_defaults.default_tip_material_profile_for_family("A2"),
            sensor_defaults.TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
        )

    def test_model_options_include_phase1_families(self):
        options = list_sensor_model_options(DATA_DIR)
        self.assertIn("ideal", options)
        self.assertIn("P1", options)
        self.assertIn("N1", options)
        self.assertIn("A2", options)

    def test_sensor_preset_returns_phase1_n1_defaults(self):
        cfg = sensor_preset_for_model("N1", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "N1")
        self.assertEqual(cfg.get("processor"), "analytical")
        self.assertEqual(int(cfg.get("channel", -1)), 0)
        self.assertEqual(str(cfg.get("tip_body")), sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        self.assertIn("analytical", cfg)
        tip_params = cfg.get("tip_xml", {}).get("params", {})
        self.assertEqual(
            str(tip_params.get("tip_contact_profile")),
            sensor_defaults.default_tip_contact_profile_for_family("N1"),
        )
        self.assertEqual(
            str(tip_params.get("tip_material_profile")),
            sensor_defaults.default_tip_material_profile_for_family("N1"),
        )

    def test_sensor_preset_returns_phase1_a2_defaults(self):
        cfg = sensor_preset_for_model("A2", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "A2")
        self.assertEqual(cfg.get("processor"), "surrogate")
        self.assertEqual(str(cfg.get("tip_body")), sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        self.assertIn("surrogate", cfg)
        tip_params = cfg.get("tip_xml", {}).get("params", {})
        self.assertEqual(
            str(tip_params.get("tip_contact_profile")),
            sensor_defaults.default_tip_contact_profile_for_family("A2"),
        )
        self.assertEqual(
            str(tip_params.get("tip_material_profile")),
            sensor_defaults.default_tip_material_profile_for_family("A2"),
        )

    def test_sensor_preset_returns_ideal_tip_backend_defaults(self):
        cfg = sensor_preset_for_model("ideal", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "ideal")
        self.assertEqual(cfg.get("processor"), "ideal")
        self.assertEqual(str(cfg.get("tip_body")), sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        tip_params = cfg.get("tip_xml", {}).get("params", {})
        self.assertEqual(
            str(tip_params.get("tip_contact_profile")),
            sensor_defaults.default_tip_contact_profile_for_family("ideal"),
        )
        self.assertEqual(
            str(tip_params.get("tip_material_profile")),
            sensor_defaults.default_tip_material_profile_for_family("ideal"),
        )

    def test_legacy_variant_names_are_no_longer_supported(self):
        n1_cfg = sensor_preset_for_model("N1_bent", sensor_name="tactile_left_tip")
        a2_cfg = sensor_preset_for_model("A2_straight", sensor_name="tactile_left_tip")
        self.assertEqual(n1_cfg.get("model"), "ideal")
        self.assertEqual(a2_cfg.get("model"), "ideal")

    def test_recommended_model_is_n1_for_tactile(self):
        self.assertEqual(
            recommended_model_for_sensor("pincer/any.xml", "tactile_left_tip", fallback_index=0, total=2),
            "N1",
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
        self.assertEqual(str(overrides["tactile_left_tip"].get("model")), "N1")
        self.assertEqual(str(overrides["tactile_right_tip"].get("model")), "N1")


if __name__ == "__main__":
    unittest.main()

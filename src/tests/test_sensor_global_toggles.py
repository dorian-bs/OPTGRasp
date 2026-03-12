import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.ui.runtime.physics.sensor_config import build_active_sensor_config


class TestSensorConfigBehavior(unittest.TestCase):
    def _state(self):
        return SimpleNamespace(
            lock=threading.Lock(),
            sensor_model_overrides={},
            sensor_saturation_limits_enabled=True,
        )

    def test_n1_respects_per_sensor_enable_flags(self):
        state = self._state()
        test_config = {
            "tactile_left_tip": {
                "model": "N1_normal",
                "channel": 0,
                "enable_noise": True,
                "enable_deformation": True,
                "enable_physics": True,
                "noise_scale": 0.15,
            }
        }

        layout = SimpleNamespace(torque_channels=[])
        with mock.patch("robot_grasp.ui.runtime.physics.sensor_config.infer_sensor_layout", return_value=layout), mock.patch(
            "robot_grasp.ui.runtime.physics.sensor_config.auto_sensor_overrides_for_xml", return_value={}
        ):
            _, _, active_cfg, _, _ = build_active_sensor_config(
                state=state,
                test_config=test_config,
                xml_rel_path="pincer/pincer.xml",
                xml_path="does_not_exist.xml",
                available_sensors={"tactile_left_tip"},
                tactile_tokens=("tactile", "touch", "tip"),
            )

        self.assertIn("tactile_left_tip", active_cfg)
        cfg = active_cfg["tactile_left_tip"]
        self.assertTrue(bool(cfg.get("enable_physics", False)))
        self.assertTrue(bool(cfg.get("enable_deformation", False)))
        self.assertTrue(bool(cfg.get("enable_noise", False)))
        self.assertAlmostEqual(float(cfg.get("noise_scale", 0.0)), 0.15)

    def test_p1_forces_deformation_and_noise_off(self):
        state = self._state()
        test_config = {
            "tactile_left_tip": {
                "model": "P1_normal",
                "channel": 0,
                "enable_noise": True,
                "enable_deformation": True,
                "enable_physics": True,
            }
        }

        layout = SimpleNamespace(torque_channels=[])
        with mock.patch("robot_grasp.ui.runtime.physics.sensor_config.infer_sensor_layout", return_value=layout), mock.patch(
            "robot_grasp.ui.runtime.physics.sensor_config.auto_sensor_overrides_for_xml", return_value={}
        ):
            _, _, active_cfg, _, _ = build_active_sensor_config(
                state=state,
                test_config=test_config,
                xml_rel_path="pincer/pincer.xml",
                xml_path="does_not_exist.xml",
                available_sensors={"tactile_left_tip"},
                tactile_tokens=("tactile", "touch", "tip"),
            )

        cfg = active_cfg["tactile_left_tip"]
        self.assertTrue(bool(cfg.get("enable_physics", False)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))


if __name__ == "__main__":
    unittest.main()

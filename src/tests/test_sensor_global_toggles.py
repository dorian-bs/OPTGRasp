import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.ui.runtime.physics.sensor_config import build_active_sensor_config


class TestSensorGlobalToggles(unittest.TestCase):
    def _state(self, *, physics=True, deformation=True, noise=True):
        return SimpleNamespace(
            lock=threading.Lock(),
            sensor_model_overrides={},
            sensor_saturation_limits_enabled=True,
            sensor_physics_enabled=bool(physics),
            sensor_deformation_enabled=bool(deformation),
            sensor_noise_enabled=bool(noise),
            sensor_noise_scale=1.0,
        )

    def test_global_noise_toggle_forces_noise_off(self):
        state = self._state(physics=True, deformation=True, noise=False)
        test_config = {
            "tactile_left_tip": {
                "model": "N1_normal",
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

        self.assertIn("tactile_left_tip", active_cfg)
        self.assertFalse(bool(active_cfg["tactile_left_tip"].get("enable_noise", True)))

    def test_global_physics_toggle_forces_physics_and_noise_off(self):
        state = self._state(physics=False, deformation=True, noise=True)
        test_config = {
            "tactile_left_tip": {
                "model": "N1_normal",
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
        self.assertFalse(bool(cfg.get("enable_physics", True)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))


if __name__ == "__main__":
    unittest.main()

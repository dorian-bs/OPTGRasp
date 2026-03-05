import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.ui.runtime.physics.mixins.env import PhysicsThreadEnvMixin


class _DummyEnv(PhysicsThreadEnvMixin):
    def __init__(self, state, test_config):
        self.state = state
        self.test_config = dict(test_config)
        self.sensor_layout = None
        self.active_sensor_names = []

    @staticmethod
    def _available_sensor_names_from_xml(xml_path):
        _ = xml_path
        return {"tactile_left_tip"}

    @staticmethod
    def _plugin_tactile_tokens():
        return ("tactile", "touch", "tip")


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
        dummy = _DummyEnv(
            state,
            test_config={
                "tactile_left_tip": {
                    "model": "N1_normal",
                    "channel": 0,
                    "enable_noise": True,
                    "enable_deformation": True,
                    "enable_physics": True,
                }
            },
        )

        layout = SimpleNamespace(torque_channels=[])
        with mock.patch("robot_grasp.ui.runtime.physics.mixins.env.infer_sensor_layout", return_value=layout), mock.patch(
            "robot_grasp.ui.runtime.physics.mixins.env.auto_sensor_overrides_for_xml", return_value={}
        ):
            _, active_cfg, _ = dummy._build_active_sensor_config("pincer/pincer.xml", "does_not_exist.xml")

        self.assertIn("tactile_left_tip", active_cfg)
        self.assertFalse(bool(active_cfg["tactile_left_tip"].get("enable_noise", True)))

    def test_global_physics_toggle_forces_physics_and_noise_off(self):
        state = self._state(physics=False, deformation=True, noise=True)
        dummy = _DummyEnv(
            state,
            test_config={
                "tactile_left_tip": {
                    "model": "N1_normal",
                    "channel": 0,
                    "enable_noise": True,
                    "enable_deformation": True,
                    "enable_physics": True,
                }
            },
        )

        layout = SimpleNamespace(torque_channels=[])
        with mock.patch("robot_grasp.ui.runtime.physics.mixins.env.infer_sensor_layout", return_value=layout), mock.patch(
            "robot_grasp.ui.runtime.physics.mixins.env.auto_sensor_overrides_for_xml", return_value={}
        ):
            _, active_cfg, _ = dummy._build_active_sensor_config("pincer/pincer.xml", "does_not_exist.xml")

        cfg = active_cfg["tactile_left_tip"]
        self.assertFalse(bool(cfg.get("enable_physics", True)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))


if __name__ == "__main__":
    unittest.main()

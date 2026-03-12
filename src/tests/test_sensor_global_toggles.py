import threading
import tempfile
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

    def test_n1_strips_deprecated_enable_flags(self):
        state = self._state()
        test_config = {
            "tactile_left_tip": {
                "model": "N1",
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
        self.assertEqual(str(cfg.get("model")), "N1")
        self.assertEqual(str(cfg.get("processor")), "analytical")
        self.assertNotIn("enable_physics", cfg)
        self.assertNotIn("enable_deformation", cfg)
        self.assertNotIn("enable_noise", cfg)
        self.assertNotIn("noise_scale", cfg)

    def test_p1_strips_deprecated_enable_flags(self):
        state = self._state()
        test_config = {
            "tactile_left_tip": {
                "model": "P1",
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
        self.assertEqual(str(cfg.get("model")), "P1")
        self.assertEqual(str(cfg.get("processor")), "passive")
        self.assertNotIn("enable_physics", cfg)
        self.assertNotIn("enable_deformation", cfg)
        self.assertNotIn("enable_noise", cfg)

    def test_non_modular_xml_keeps_selected_modeled_family(self):
        xml_non_modular = """\
<mujoco model="plain_tip">
  <worldbody/>
</mujoco>
"""
        with tempfile.NamedTemporaryFile(suffix=".xml", mode="w", delete=True) as tmp:
            tmp.write(xml_non_modular)
            tmp.flush()

            state = self._state()
            test_config = {
                "tactile_left_tip": {
                    "model": "N1",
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
                    xml_rel_path="pincer/two_finger/pincer_lifting.xml",
                    xml_path=tmp.name,
                    available_sensors={"tactile_left_tip"},
                    tactile_tokens=("tactile", "touch", "tip"),
                )

        cfg = active_cfg["tactile_left_tip"]
        self.assertEqual(str(cfg.get("model")), "N1")
        self.assertEqual(str(cfg.get("processor")), "analytical")
        self.assertNotIn("enable_physics", cfg)
        self.assertNotIn("enable_deformation", cfg)
        self.assertNotIn("enable_noise", cfg)

    def test_modular_xml_keeps_selected_modeled_family(self):
        xml_modular = """\
<mujoco model="modular_tip">
  <custom>
    <numeric name="supports_modeled_tip_blocks" data="1"/>
  </custom>
  <worldbody/>
</mujoco>
"""
        with tempfile.NamedTemporaryFile(suffix=".xml", mode="w", delete=True) as tmp:
            tmp.write(xml_modular)
            tmp.flush()

            state = self._state()
            test_config = {
                "tactile_left_tip": {
                    "model": "A2",
                    "channel": 0,
                    "enable_noise": False,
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
                    xml_rel_path="pincer/two_finger/pincer_lifting_modular_tips.xml",
                    xml_path=tmp.name,
                    available_sensors={"tactile_left_tip"},
                    tactile_tokens=("tactile", "touch", "tip"),
                )

        cfg = active_cfg["tactile_left_tip"]
        self.assertEqual(str(cfg.get("model")), "A2")
        self.assertEqual(str(cfg.get("processor")), "surrogate")
        self.assertNotIn("enable_physics", cfg)


if __name__ == "__main__":
    unittest.main()

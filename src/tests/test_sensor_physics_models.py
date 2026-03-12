import tempfile
import unittest

from robot_grasp.robotics.sensing.factory import (
    build_sensor_processor,
    infer_default_sensor_context,
    infer_is_ac_model,
    infer_is_electrical_model,
)
from robot_grasp.robotics.sensing.models import IdealSensor


class TestSensorPhysicsModels(unittest.TestCase):
    def test_factory_always_returns_ideal_sensor(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "A1_electrical_surface", "channel": 4},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, IdealSensor)
        self.assertEqual(str(cfg.get("model")), "ideal")
        self.assertEqual(int(cfg.get("channel", -1)), 4)
        self.assertEqual(str(cfg.get("processor")), "ideal")
        self.assertFalse(bool(cfg.get("enable_physics", True)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))
        self.assertFalse(bool(ctx.get("is_ac", True)))
        self.assertFalse(bool(ctx.get("is_electrical", True)))

    def test_inference_helpers_are_disabled_for_non_ideal_families(self):
        self.assertFalse(infer_is_ac_model("A2_normal"))
        self.assertFalse(infer_is_electrical_model("A1_electrical_surface"))
        ctx = infer_default_sensor_context("N1_normal")
        self.assertEqual(ctx.get("benchmark_mode"), "ideal")


if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
import warnings
from pathlib import Path

import numpy as np

from robot_grasp.robotics.sensing.factory import (
    build_sensor_processor,
    infer_default_sensor_context,
    infer_is_ac_model,
    infer_is_electrical_model,
    infer_is_passive_model,
)
from robot_grasp.robotics.sensing.models import (
    AnalyticalPneumaticSensor,
    IdealSensor,
    PassiveMechanicalSensor,
    SurrogateSensor,
)


class TestSensorPhysicsModels(unittest.TestCase):
    def test_factory_routes_passive_p1(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "P1_normal", "channel": 2},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, PassiveMechanicalSensor)
        self.assertEqual(str(cfg.get("model")), "P1_normal")
        self.assertEqual(int(cfg.get("channel", -1)), 2)
        self.assertEqual(str(cfg.get("processor")), "passive")
        self.assertTrue(bool(cfg.get("enable_physics", False)))
        self.assertFalse(bool(cfg.get("enable_deformation", True)))
        self.assertFalse(bool(cfg.get("enable_noise", True)))
        self.assertTrue(bool(ctx.get("is_passive", False)))

    def test_factory_routes_analytical_n1(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, _ = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "N1_normal", "channel": 1},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, AnalyticalPneumaticSensor)
        self.assertEqual(str(cfg.get("processor")), "analytical")
        reading = float(sensor.read(1.2, context={"compression_depth_m": 0.0004}))
        inferred_force = float(sensor.infer_force(reading))
        self.assertGreaterEqual(reading, 0.0)
        self.assertGreaterEqual(inferred_force, 0.0)
        self.assertEqual(sensor.signal_vector().shape, (1,))

    def test_factory_routes_surrogate_a2(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_right_tip",
                config_value={"model": "A2_normal", "channel": 0},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, SurrogateSensor)
        self.assertEqual(str(cfg.get("processor")), "surrogate")
        self.assertTrue(bool(ctx.get("is_ac", False)))

        _ = sensor.read(
            0.9,
            context={
                "contact_xy": [0.001, -0.002],
                "compression_depth_m": 0.0015,
            },
        )
        signal = sensor.signal_vector()
        self.assertGreater(signal.size, 0)

    def test_surrogate_artifact_relative_path_is_resolved_from_repo_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            data_dir = repo_root / "data" / "sensor_models"
            artifact_path = repo_root / "data" / "sensor_models" / "surrogate" / "A2_surrogate.npz"
            artifact_path.parent.mkdir(parents=True, exist_ok=True)

            # Single-layer network: y = x @ W + b.
            # With W=0 and b=1, every output channel should be 1.
            np.savez(
                str(artifact_path),
                output_dim=np.array(4, dtype=np.int64),
                weights_0=np.zeros((3, 4), dtype=np.float64),
                biases_0=np.ones((4,), dtype=np.float64),
            )

            sensor, cfg, _ = build_sensor_processor(
                sensor_name="tactile_right_tip",
                config_value={
                    "model": "A2_normal",
                    "surrogate": {
                        "artifact_path": "data/sensor_models/surrogate/A2_surrogate.npz",
                        "output_dim": 4,
                    },
                },
                data_dir=data_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, SurrogateSensor)
        self.assertIn("surrogate", cfg)
        self.assertTrue(str(cfg["surrogate"].get("artifact_path", "")).endswith("A2_surrogate.npz"))

        _ = sensor.read(0.7, context={"contact_xy": [0.0, 0.0], "compression_depth_m": 0.001})
        signal = sensor.signal_vector()
        self.assertEqual(signal.shape, (4,))
        self.assertTrue(np.allclose(signal, np.ones((4,), dtype=np.float64)))

    def test_unknown_model_falls_back_to_ideal(self):
        with tempfile.TemporaryDirectory() as tmp_dir, warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            sensor, cfg, _ = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "X9_unknown", "channel": 0},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, IdealSensor)
        self.assertEqual(str(cfg.get("model")), "ideal")
        self.assertTrue(any("not implemented in phase-1 routing" in str(w.message) for w in captured))

    def test_inference_helpers_match_phase1_families(self):
        self.assertTrue(infer_is_ac_model("A2_normal"))
        self.assertFalse(infer_is_electrical_model("A1_electrical_surface"))
        self.assertTrue(infer_is_passive_model("P1_normal"))
        ctx = infer_default_sensor_context("N1_normal")
        self.assertEqual(ctx.get("benchmark_mode"), "analytical")


if __name__ == "__main__":
    unittest.main()

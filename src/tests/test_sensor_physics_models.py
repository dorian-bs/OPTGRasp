import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from robot_grasp.sensing.factory import build_sensor_processor
from robot_grasp.sensing.models import (
    ACModeledSensor,
    FingerDeformationModel,
    FingerDeformationParams,
    ModeledDataSensor,
)


class TestSensorPhysicsModels(unittest.TestCase):
    def test_finger_deformation_shows_hysteresis(self):
        model = FingerDeformationModel(
            FingerDeformationParams(
                stiffness_n_per_m=2000.0,
                nonlinear_stiffness_n_per_m3=1.0e6,
                max_deflection_m=0.012,
                loading_tau_s=0.02,
                unloading_tau_s=0.12,
                hysteresis_ratio=0.45,
            )
        )

        loading = []
        for force in np.linspace(0.0, 3.0, 25):
            loading.append(model.step(float(force), dt=0.01).displacement_m)

        unloading = []
        for force in np.linspace(3.0, 0.0, 25):
            unloading.append(model.step(float(force), dt=0.01).displacement_m)

        self.assertGreater(float(np.max(loading)), 0.0)
        self.assertGreater(float(np.mean(unloading[:8])), float(np.mean(loading[:8])))

    def test_ac_modeled_sensor_reacts_to_temperature_and_human_touch(self):
        mat_data = {
            "forces": np.array([0.0, 1.0, 2.0, 3.0], dtype=np.float64),
            "measurements": np.array(
                [
                    [100.0, 101.0, 102.0, 103.0],
                    [130.0, 131.0, 132.0, 133.0],
                    [170.0, 171.0, 172.0, 173.0],
                    [220.0, 221.0, 222.0, 223.0],
                ],
                dtype=np.float64,
            ),
        }

        with mock.patch("robot_grasp.sensing.models.sio.loadmat", return_value=mat_data):
            sensor = ACModeledSensor(
                "dummy.mat",
                channel_idx=2,
                clean_data=False,
                noise=False,
                saturate_limits=False,
                ac_config={"line_noise_amplitude": 0.0},
            )

        sensor.reset()
        baseline = float(sensor.read(1.2, dt=0.01, context={"temperature_c": 25.0, "human_touch": False}))

        sensor.reset()
        hot = float(sensor.read(1.2, dt=0.01, context={"temperature_c": 35.0, "human_touch": False}))

        sensor.reset()
        human_touch = float(sensor.read(1.2, dt=0.01, context={"temperature_c": 25.0, "human_touch": True}))

        self.assertNotEqual(hot, baseline)
        self.assertGreater(human_touch, baseline)
        self.assertGreaterEqual(float(sensor.infer_force(human_touch)), 0.0)

    def test_sensor_factory_selects_ac_model_family(self):
        mat_data = {
            "forces": np.array([0.0, 1.0, 2.0, 3.0], dtype=np.float64),
            "measurements": np.array(
                [
                    [10.0, 20.0],
                    [11.0, 21.0],
                    [12.0, 22.0],
                    [13.0, 23.0],
                ],
                dtype=np.float64,
            ),
        }

        with tempfile.TemporaryDirectory() as tmp_dir:
            dummy_path = Path(tmp_dir) / "sensor_G1_normal.mat"
            dummy_path.write_bytes(b"mat")

            with mock.patch("robot_grasp.sensing.factory.resolve_sensor_model_mat_path", return_value=dummy_path), mock.patch(
                "robot_grasp.sensing.models.sio.loadmat", return_value=mat_data
            ):
                ac_sensor, cfg, ctx = build_sensor_processor(
                    sensor_name="tactile_left_tip",
                    config_value={"model": "G1_normal", "channel": 1},
                    data_dir=tmp_dir,
                    saturate_limits=False,
                )

                dc_sensor, _, _ = build_sensor_processor(
                    sensor_name="tactile_left_tip",
                    config_value={"model": "N1_normal", "channel": 0},
                    data_dir=tmp_dir,
                    saturate_limits=False,
                )

        self.assertIsInstance(ac_sensor, ACModeledSensor)
        self.assertIsInstance(dc_sensor, ModeledDataSensor)
        self.assertEqual(int(cfg.get("channel", -1)), 1)
        self.assertTrue(bool(ctx.get("is_ac", False)))


if __name__ == "__main__":
    unittest.main()

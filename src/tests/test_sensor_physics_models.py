import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from robot_grasp.robotics.sensing.factory import build_sensor_processor
from robot_grasp.robotics.sensing.models import (
    ACModeledSensor,
    ElectricalPhysicsSensor,
    FingerDeformationModel,
    FingerDeformationParams,
    IdealSensor,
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

        with mock.patch("robot_grasp.robotics.sensing.models.sio.loadmat", return_value=mat_data):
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

            with mock.patch("robot_grasp.robotics.sensing.factory.resolve_sensor_model_mat_path", return_value=dummy_path), mock.patch(
                "robot_grasp.robotics.sensing.models.sio.loadmat", return_value=mat_data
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

    def test_ac_line_noise_is_disabled_when_noise_flag_is_off(self):
        mat_data = {
            "forces": np.array([0.0, 1.0, 2.0, 3.0], dtype=np.float64),
            "measurements": np.array(
                [
                    [100.0, 101.0],
                    [140.0, 141.0],
                    [190.0, 191.0],
                    [250.0, 251.0],
                ],
                dtype=np.float64,
            ),
        }

        with mock.patch("robot_grasp.robotics.sensing.models.sio.loadmat", return_value=mat_data):
            sensor = ACModeledSensor(
                "dummy.mat",
                channel_idx=0,
                clean_data=False,
                noise=False,
                enable_deformation=False,
                saturate_limits=False,
                ac_config={"line_noise_amplitude": 1.0, "line_noise_hz": 50.0},
            )

        r1 = float(sensor.read(1.0, dt=0.01, context={"temperature_c": 25.0, "human_touch": False}))
        r2 = float(sensor.read(1.0, dt=0.01, context={"temperature_c": 25.0, "human_touch": False}))
        self.assertAlmostEqual(r1, r2, places=7)

    def test_sensor_factory_selects_electrical_model_without_mat(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={
                    "model": "A1_electrical_surface",
                    "processor": "electrical_capacitive",
                    "enable_noise": False,
                    "enable_deformation": False,
                },
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, ElectricalPhysicsSensor)
        self.assertEqual(str(cfg.get("model")), "A1_electrical_surface")
        self.assertTrue(bool(ctx.get("is_electrical", False)))

    def test_sensor_factory_uses_ideal_fallback_for_passive_family(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "P1_normal", "channel": 0},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, IdealSensor)
        self.assertEqual(str(cfg.get("model")), "P1_normal")
        self.assertTrue(bool(ctx.get("is_passive", False)))

    def test_electrical_sensor_response_changes_with_contact_location(self):
        geometry_xml = """<sensor_geometry id='test_asym' dof='surface' tip_radius_m='0.01' spread_sigma_m='0.0025'>
  <site name='left' pos='-0.006 0 0' area_scale='1.0' normal_gain='1.0' shear_gain='0.0' sensitivity='1.4' />
  <site name='right' pos='0.006 0 0' area_scale='1.0' normal_gain='1.0' shear_gain='0.0' sensitivity='0.7' />
</sensor_geometry>
"""
        with tempfile.TemporaryDirectory() as tmp_dir:
            geo_dir = Path(tmp_dir) / "sensor_geometry"
            geo_dir.mkdir(parents=True, exist_ok=True)
            (geo_dir / "test_asym.xml").write_text(geometry_xml, encoding="utf-8")

            sensor = ElectricalPhysicsSensor(
                model_name="R1_electrical_quadrant",
                data_dir=tmp_dir,
                sensor_name="tactile_left_tip",
                processor_hint="electrical_piezoresistive",
                geometry_config={"model": "test_asym"},
                electrical_config={
                    "circuit": "piezoresistive_bridge",
                    "adc_gain": 1000.0,
                    "adc_offset": 0.0,
                    "excitation_v": 3.3,
                    "gauge_factor": 2.0,
                    "strain_per_newton": 0.0007,
                },
                noise=False,
                enable_deformation=False,
                saturate_limits=False,
            )

            left_hit = float(sensor.read(2.0, dt=0.01, context={"contact_xy": [-0.006, 0.0]}))
            sensor.reset()
            right_hit = float(sensor.read(2.0, dt=0.01, context={"contact_xy": [0.006, 0.0]}))

        self.assertNotEqual(left_hit, right_hit)
        self.assertGreater(left_hit, right_hit)

    def test_electrical_capacitive_ripple_disabled_when_noise_off(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor = ElectricalPhysicsSensor(
                model_name="A1_electrical_surface",
                data_dir=tmp_dir,
                processor_hint="electrical_capacitive",
                electrical_config={
                    "circuit": "capacitive_ac",
                    "adc_gain": 900.0,
                    "adc_offset": 100.0,
                    "drive_frequency_hz": 85000.0,
                },
                noise=False,
                enable_deformation=False,
                saturate_limits=False,
            )

            c = {"contact_xy": [0.0, 0.0], "contact_tangent_force_xy": [0.0, 0.0], "temperature_c": 25.0}
            r1 = float(sensor.read(1.0, dt=0.01, context=c))
            r2 = float(sensor.read(1.0, dt=0.01, context=c))

        self.assertAlmostEqual(r1, r2, places=7)


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest import mock

import numpy as np

from robot_grasp.robotics.sensing.models import ModeledDataSensor


class TestSensorChannelBounds(unittest.TestCase):
    def test_out_of_range_channel_is_clamped_to_last_available(self):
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

        with mock.patch("robot_grasp.robotics.sensing.models.sio.loadmat", return_value=mat_data):
            sensor = ModeledDataSensor(
                "dummy.mat",
                channel_idx=999,
                method="interp",
                clean_data=False,
                noise=False,
            )

        self.assertEqual(sensor.channel_idx, 1)
        self.assertAlmostEqual(float(sensor.read(0.0)), 20.0, places=6)

    def test_single_channel_data_always_uses_channel_zero(self):
        mat_data = {
            "forces": np.array([0.0, 1.0, 2.0, 3.0], dtype=np.float64),
            "measurements": np.array([[10.0], [11.0], [12.0], [13.0]], dtype=np.float64),
        }

        with mock.patch("robot_grasp.robotics.sensing.models.sio.loadmat", return_value=mat_data):
            sensor = ModeledDataSensor(
                "dummy.mat",
                channel_idx=42,
                method="interp",
                clean_data=False,
                noise=False,
            )

        self.assertEqual(sensor.channel_idx, 0)
        self.assertAlmostEqual(float(sensor.read(0.0)), 10.0, places=6)

    def test_saturation_can_be_disabled_for_modeled_sensor(self):
        mat_data = {
            "forces": np.array([0.0, 1.0, 2.0, 3.0], dtype=np.float64),
            "measurements": np.array([[10.0], [11.0], [12.0], [13.0]], dtype=np.float64),
        }

        with mock.patch("robot_grasp.robotics.sensing.models.sio.loadmat", return_value=mat_data):
            sensor = ModeledDataSensor(
                "dummy.mat",
                channel_idx=0,
                method="interp",
                clean_data=False,
                noise=False,
                saturate_limits=False,
            )

        self.assertAlmostEqual(float(sensor.read(4.0)), 14.0, places=6)


if __name__ == "__main__":
    unittest.main()

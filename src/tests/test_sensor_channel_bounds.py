import unittest

import numpy as np

from robot_grasp.robotics.sensing.models import IdealSensor


class TestSensorChannelBounds(unittest.TestCase):
    def test_ideal_sensor_passes_scalar_values_through(self):
        sensor = IdealSensor()
        self.assertAlmostEqual(float(sensor.read(3.5)), 3.5, places=6)
        self.assertAlmostEqual(float(sensor.infer_force(2.25)), 2.25, places=6)

    def test_ideal_sensor_passes_vector_values_through(self):
        sensor = IdealSensor()
        reading = np.array([1.0, 2.0, 3.0], dtype=np.float64)
        out = sensor.read(reading)
        self.assertTrue(np.allclose(out, reading))
        inferred = sensor.infer_force(out)
        self.assertTrue(np.allclose(inferred, reading))


if __name__ == "__main__":
    unittest.main()

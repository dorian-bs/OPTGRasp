"""Regression and contract coverage for tests.test_sensor_channel_bounds.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.sensing.models.IdealSensor`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

import numpy as np

from robot_grasp.robotics.sensing.models import IdealSensor


class TestSensorChannelBounds(unittest.TestCase):
    """Validate ideal sensor pass-through for scalar and vector channel values."""
    def test_ideal_sensor_passes_scalar_values_through(self):
        """Validate ideal sensor passes scalar values through."""
        sensor = IdealSensor()
        self.assertAlmostEqual(float(sensor.read(3.5)), 3.5, places=6)
        self.assertAlmostEqual(float(sensor.infer_force(2.25)), 2.25, places=6)

    def test_ideal_sensor_passes_vector_values_through(self):
        """Validate ideal sensor passes vector values through."""
        sensor = IdealSensor()
        reading = np.array([1.0, 2.0, 3.0], dtype=np.float64)
        out = sensor.read(reading)
        self.assertTrue(np.allclose(out, reading))
        inferred = sensor.infer_force(out)
        self.assertTrue(np.allclose(inferred, reading))


if __name__ == "__main__":
    unittest.main()

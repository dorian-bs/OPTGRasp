import unittest

import numpy as np

from robot_grasp.ui.dashboard.mixins.optimization import UIOptimizationMixin


class TestOptimizationScaleNormalization(unittest.TestCase):
    def test_candidate_vector_is_unit_normalized_for_mixed_scales(self):
        specs = [
            {"key": "young", "lo": 1_000.0, "hi": 200_000.0, "integer": False},
            {"key": "damping", "lo": 0.0, "hi": 0.35, "integer": False},
            {"key": "poisson", "lo": 0.0, "hi": 0.49, "integer": False},
            {"key": "mpc_horizon", "lo": 5.0, "hi": 10.0, "integer": True},
        ]
        candidate = {
            "young": 120_000.0,
            "damping": 0.21,
            "poisson": 0.31,
            "mpc_horizon": 8,
        }

        vec = UIOptimizationMixin._candidate_to_vector(candidate, specs)

        self.assertEqual(vec.shape[0], 4)
        self.assertTrue(np.all(vec >= 0.0))
        self.assertTrue(np.all(vec <= 1.0))

    def test_vector_to_candidate_roundtrip_preserves_values(self):
        specs = [
            {"key": "young", "lo": 1_000.0, "hi": 200_000.0, "integer": False},
            {"key": "damping", "lo": 0.0, "hi": 0.35, "integer": False},
            {"key": "poisson", "lo": 0.0, "hi": 0.49, "integer": False},
            {"key": "mpc_horizon", "lo": 5.0, "hi": 10.0, "integer": True},
        ]
        base = {}
        candidate = {
            "young": 55_000.0,
            "damping": 0.11,
            "poisson": 0.27,
            "mpc_horizon": 7,
        }

        unit_vec = UIOptimizationMixin._candidate_to_vector(candidate, specs)
        restored = UIOptimizationMixin._vector_to_candidate(base, specs, unit_vec)

        self.assertAlmostEqual(restored["young"], candidate["young"], places=6)
        self.assertAlmostEqual(restored["damping"], candidate["damping"], places=6)
        self.assertAlmostEqual(restored["poisson"], candidate["poisson"], places=6)
        self.assertEqual(restored["mpc_horizon"], candidate["mpc_horizon"])


if __name__ == "__main__":
    unittest.main()

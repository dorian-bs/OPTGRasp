"""Regression and contract coverage for N1 multi-channel aggregation.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for the
    AnalyticalPneumaticSensor multi-channel aggregation logic.
Key collaborators:
    - `robot_grasp.robotics.sensing.models.AnalyticalPneumaticSensor`
Invariants and safety constraints:
    - Tests encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

import numpy as np

from robot_grasp.robotics.sensing.models import AnalyticalPneumaticSensor


class TestN1MultiChannelAggregation(unittest.TestCase):
    """Validate multi-channel aggregation per docs/reference/n1-equation-sheet.md."""

    def test_n1_single_channel_unchanged(self):
        """Single-channel input is returned as-is (direct pass-through)."""
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(np.array([2.5]))
        self.assertAlmostEqual(result, 2.5, places=10)

    def test_n1_single_channel_negative_unchanged(self):
        """Single-channel negative value passes through without modification."""
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(np.array([-0.7]))
        self.assertAlmostEqual(result, -0.7, places=10)

    def test_n1_single_channel_zero(self):
        """Single-channel zero passes through."""
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(np.array([0.0]))
        self.assertAlmostEqual(result, 0.0, places=10)

    def test_n1_two_channel_blend_weights_sum_to_one(self):
        """Two-channel blend weights (blend and 1-blend) implicitly sum to one.

        F_agg = blend * Fmax + (1 - blend) * Favg
        where blend = clip(|Fmax - Fmin| / 1.2, 0, 1).
        The two coefficients applied are ``blend`` and ``(1 - blend)``,
        which always sum to 1.
        """
        forces = np.array([1.0, 3.0])
        f_avg = np.mean(forces)
        f_max = np.max(forces)
        f_min = np.min(forces)
        blend = float(np.clip(abs(f_max - f_min) / 1.2, 0.0, 1.0))

        # Verify blend weight is in [0, 1]
        self.assertGreaterEqual(blend, 0.0)
        self.assertLessEqual(blend, 1.0)

        # Verify the weights sum to 1
        self.assertAlmostEqual(blend + (1.0 - blend), 1.0, places=15)

        # Verify the aggregate matches the documented formula
        expected = blend * f_max + (1.0 - blend) * f_avg
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(forces)
        self.assertAlmostEqual(result, expected, places=10)

    def test_n1_two_channel_identical_forces_return_mean(self):
        """When both channels report the same force, spread is zero so blend=0
        and the result equals the mean (which equals either channel)."""
        forces = np.array([1.5, 1.5])
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(forces)
        self.assertAlmostEqual(result, 1.5, places=10)

    def test_n1_two_channel_large_spread_saturates_blend(self):
        """When spread >= 1.2, blend saturates at 1.0 and F_agg = Fmax."""
        forces = np.array([0.0, 2.0])
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(forces)
        self.assertAlmostEqual(result, 2.0, places=10)

    def test_n1_three_channel_quantile_aggregation_rejects_outlier(self):
        """Three-channel aggregation uses Q25+mean blend that suppresses outliers.

        F_agg = 0.65 * Q25 + 0.35 * mean
        An outlier high value is dampened because Q25 is unaffected by it.
        """
        # Two normal channels and one outlier
        normal = np.array([1.0, 1.0, 1.0])
        with_outlier = np.array([1.0, 1.0, 10.0])

        agg_normal = AnalyticalPneumaticSensor.aggregate_channel_forces(normal)
        agg_outlier = AnalyticalPneumaticSensor.aggregate_channel_forces(with_outlier)

        # Normal case: Q25=1.0, mean=1.0 -> 0.65*1.0 + 0.35*1.0 = 1.0
        self.assertAlmostEqual(agg_normal, 1.0, places=10)

        # Outlier case: Q25=1.0, mean=4.0 -> 0.65*1.0 + 0.35*4.0 = 2.05
        expected_q25 = float(np.percentile(with_outlier, 25))
        expected_mean = float(np.mean(with_outlier))
        expected = 0.65 * expected_q25 + 0.35 * expected_mean
        self.assertAlmostEqual(agg_outlier, expected, places=10)

        # The outlier aggregate should be much less than the outlier value
        self.assertLess(agg_outlier, 5.0)
        # But higher than the normal aggregate
        self.assertGreater(agg_outlier, agg_normal)

    def test_n1_three_channel_formula_values(self):
        """Validate exact formula output for known 3-channel input."""
        forces = np.array([2.0, 4.0, 6.0])
        q25 = float(np.percentile(forces, 25))
        mean_val = float(np.mean(forces))
        expected = 0.65 * q25 + 0.35 * mean_val
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(forces)
        self.assertAlmostEqual(result, expected, places=10)

    def test_n1_five_channel_aggregation(self):
        """Five-channel case follows the 3+ aggregation path."""
        forces = np.array([0.5, 1.0, 1.5, 2.0, 2.5])
        q25 = float(np.percentile(forces, 25))
        mean_val = float(np.mean(forces))
        expected = 0.65 * q25 + 0.35 * mean_val
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(forces)
        self.assertAlmostEqual(result, expected, places=10)

    def test_n1_empty_channels_returns_zero(self):
        """Empty channel array returns zero."""
        result = AnalyticalPneumaticSensor.aggregate_channel_forces(np.array([]))
        self.assertAlmostEqual(result, 0.0, places=10)


if __name__ == "__main__":
    unittest.main()

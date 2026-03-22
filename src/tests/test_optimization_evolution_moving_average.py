import unittest

from robot_grasp.ui.dashboard.mixins.plotting import UIPlottingMixin


class TestOptimizationEvolutionMovingAverage(unittest.TestCase):
    def test_rolling_average_uses_population_window(self):
        values = [0.0, 1.0, 0.0, 1.0, 0.0]

        out = UIPlottingMixin._rolling_average(values, window=3)

        self.assertEqual(len(out), len(values))
        self.assertEqual(out, [0.0, 0.5, 1.0 / 3.0, 2.0 / 3.0, 1.0 / 3.0])

    def test_rolling_average_window_is_clamped_to_one(self):
        values = [0.1, 0.2, 0.3]

        out_zero = UIPlottingMixin._rolling_average(values, window=0)
        out_negative = UIPlottingMixin._rolling_average(values, window=-5)

        for actual, expected in zip(out_zero, values):
            self.assertAlmostEqual(actual, expected, places=12)
        for actual, expected in zip(out_negative, values):
            self.assertAlmostEqual(actual, expected, places=12)


if __name__ == "__main__":
    unittest.main()

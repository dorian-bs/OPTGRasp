"""Regression and contract coverage for tests.test_optimization_evolution_moving_average.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.plotting.UIPlottingMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

import pytest

from robot_grasp.ui.dashboard.analysis.plotting import UIPlottingMixin


class TestOptimizationEvolutionMovingAverage(unittest.TestCase):
    """Validate rolling average windowing and evolution x-axis limit sliding."""
    def test_rolling_average_uses_population_window(self):
        """Validate rolling average uses population window."""
        values = [0.0, 1.0, 0.0, 1.0, 0.0]

        out = UIPlottingMixin._rolling_average(values, window=3)

        self.assertEqual(len(out), len(values))
        self.assertEqual(out, [0.0, 0.5, 1.0 / 3.0, 2.0 / 3.0, 1.0 / 3.0])

    # test_rolling_average_window_is_clamped_to_one moved to standalone parametrized function

    def test_evolution_x_axis_limits_slide_with_trimmed_history(self):
        """Validate evolution x axis limits slide with trimmed history."""
        x_hist = [351.0, 352.0, 353.0, 700.0]

        left, right = UIPlottingMixin._optimization_evolution_x_axis_limits(x_hist)

        self.assertEqual(left, 351.0)
        self.assertEqual(right, 700.25)

    def test_evolution_x_axis_limits_default_when_empty(self):
        """Validate evolution x axis limits default when empty."""
        left, right = UIPlottingMixin._optimization_evolution_x_axis_limits([])

        self.assertEqual(left, 1.0)
        self.assertEqual(right, 2.0)

    def test_rolling_average_stays_consistent_when_display_window_slides(self):
        """Validate displayed smoothing remains equal to full-history smoothing."""
        values = [float(v) for v in range(1, 13)]
        x_hist = [float(v + 1) for v in range(len(values))]
        smoothed = UIPlottingMixin._rolling_average(values, window=4)

        clipped_x, clipped_numeric, _clipped_categorical = UIPlottingMixin._clip_optimization_evolution_histories(
            x_hist,
            {"young": smoothed},
            {},
            max_points=6,
        )

        self.assertEqual(clipped_x, x_hist[-6:])
        self.assertEqual(clipped_numeric["young"], smoothed[-6:])


if __name__ == "__main__":
    unittest.main()


# --- Standalone parametrized tests (extracted from TestCase for pytest.mark.parametrize support) ---


@pytest.mark.parametrize("window", [0, -5])
def test_rolling_average_window_is_clamped_to_one(window):
    """Validate rolling average window is clamped to one."""
    values = [0.1, 0.2, 0.3]
    out = UIPlottingMixin._rolling_average(values, window=window)
    for actual, expected in zip(out, values):
        assert abs(actual - expected) < 1e-12

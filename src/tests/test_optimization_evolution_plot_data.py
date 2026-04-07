"""Regression and contract coverage for tests.test_optimization_evolution_plot_data.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
    - `robot_grasp.ui.dashboard.analysis.plotting.UIPlottingMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import collections
import threading
import unittest
from types import SimpleNamespace

from robot_grasp.ui.dashboard.analysis.plotting import UIPlottingMixin

from _test_helpers import BaseDummyOptimization


class _DummyOptimizationEvolution(BaseDummyOptimization):
    def __init__(self):
        super().__init__(state=SimpleNamespace(
            lock=threading.RLock(),
            optimization_generation_history=collections.deque(maxlen=500),
            optimization_individual_index_history=collections.deque(maxlen=500),
            optimization_evolved_numeric_history={},
            optimization_evolved_categorical_fraction_history={},
            optimization_evolved_categorical_window_history={},
        ))


class TestOptimizationEvolutionPlotData(unittest.TestCase):
    """Validate evolution plot data extraction and categorical tracking for optimization runs."""
    def test_evolution_spec_tracks_only_evolved_ranges_and_categories(self):
        """Validate evolution spec tracks only evolved ranges and categories."""
        ui = _DummyOptimizationEvolution()
        spec = ui._optimization_evolution_spec(
            sensor_groups=[["tip_a"], ["tip_b"]],
            families=["ideal", "N1"],
            scenarios=["manual_hold", "grip_pulses"],
            young_range=(1_000.0, 2_000.0),
            damping_range=(0.01, 0.30),
            poisson_range=(0.10, 0.49),
            material_cfg={
                "enabled": True,
                "mode": "continuous",
                "presets": ["balanced", "human_touch"],
            },
            controller_cfg={
                "enabled": True,
                "opt_genes": {"controller_type", "pid_kp", "mpc_horizon"},
                "types": ["PID", "MPC"],
                "pid_kp": (0.0, 10.0),
                "mpc_horizon": (5, 20),
            },
        )

        self.assertIn("young", spec["numeric_bounds"])
        self.assertIn("damping", spec["numeric_bounds"])
        self.assertIn("poisson", spec["numeric_bounds"])
        self.assertIn("pid_kp", spec["numeric_bounds"])
        self.assertIn("mpc_horizon", spec["numeric_bounds"])

        self.assertIn("family", spec["categorical_values"])
        self.assertNotIn("scenario_id", spec["categorical_values"])
        self.assertIn("sensor_group", spec["categorical_values"])
        self.assertIn("controller_type", spec["categorical_values"])

    def test_record_individual_evolution_normalizes_numeric_and_updates_fractions(self):
        """Validate record individual evolution normalizes numeric and updates fractions."""
        ui = _DummyOptimizationEvolution()
        spec = {
            "numeric_bounds": {
                "young": (1000.0, 3000.0),
            },
            "categorical_values": {
                "family": ["ideal", "N1"],
            },
        }
        category_counts = {
            "family": {"ideal": 0, "N1": 0},
        }

        count = ui._record_optimization_individual_evolution(
            {"young": 1000.0, "family": "ideal"},
            spec,
            category_counts,
            0,
            2,
        )
        count = ui._record_optimization_individual_evolution(
            {"young": 3000.0, "family": "N1"},
            spec,
            category_counts,
            count,
            2,
        )

        self.assertEqual(count, 2)
        self.assertEqual(list(ui.state.optimization_individual_index_history), [1.0, 2.0])
        self.assertEqual(list(ui.state.optimization_evolved_numeric_history["young"]), [0.0, 1.0])

        ideal_frac = list(
            ui.state.optimization_evolved_categorical_fraction_history["family"]["ideal"]
        )
        n1_frac = list(
            ui.state.optimization_evolved_categorical_fraction_history["family"]["N1"]
        )
        self.assertEqual(ideal_frac, [1.0, 0.5])
        self.assertEqual(n1_frac, [0.0, 0.5])

    def test_star_quality_normalization_inverts_penalties(self):
        """Validate star quality normalization flips lower penalties to higher quality."""
        qualities = UIPlottingMixin._optimization_star_quality_from_penalties(
            [
                [1.0, 2.0, 3.0],
                [2.0, 1.0, 4.0],
            ]
        )

        self.assertEqual(len(qualities), 2)
        self.assertAlmostEqual(float(qualities[0][0]), 1.0, places=6)
        self.assertAlmostEqual(float(qualities[1][0]), 0.0, places=6)
        self.assertAlmostEqual(float(qualities[0][1]), 0.0, places=6)
        self.assertAlmostEqual(float(qualities[1][1]), 1.0, places=6)

    def test_star_quality_normalization_handles_nan_and_flat_axes(self):
        """Validate star quality normalization handles NaN and zero-span axes deterministically."""
        qualities = UIPlottingMixin._optimization_star_quality_from_penalties(
            [
                [float("nan"), 5.0],
                [1.0, 5.0],
            ]
        )

        self.assertAlmostEqual(float(qualities[0][0]), 0.0, places=6)
        self.assertAlmostEqual(float(qualities[1][0]), 1.0, places=6)
        self.assertAlmostEqual(float(qualities[0][1]), 1.0, places=6)
        self.assertAlmostEqual(float(qualities[1][1]), 1.0, places=6)

    def test_star_polygon_xy_returns_closed_polygon(self):
        """Validate star polygon helper returns a closed path in normalized bounds."""
        x_vals, y_vals = UIPlottingMixin._optimization_star_polygon_xy([0.2, 0.4, 0.6, 0.8, 1.0, 0.5])

        self.assertEqual(len(x_vals), 7)
        self.assertEqual(len(y_vals), 7)
        self.assertAlmostEqual(float(x_vals[0]), float(x_vals[-1]), places=9)
        self.assertAlmostEqual(float(y_vals[0]), float(y_vals[-1]), places=9)
        self.assertTrue(all(abs(float(v)) <= 1.0 for v in x_vals))
        self.assertTrue(all(abs(float(v)) <= 1.0 for v in y_vals))


if __name__ == "__main__":
    unittest.main()

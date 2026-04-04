"""Regression and contract coverage for tests.test_optimization_evolution_plot_data.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import collections
import threading
import unittest
from types import SimpleNamespace

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin


class _DummyOptimizationEvolution(UIOptimizationMixin):
    def __init__(self):
        self.state = SimpleNamespace(
            lock=threading.RLock(),
            optimization_generation_history=collections.deque(maxlen=500),
            optimization_individual_index_history=collections.deque(maxlen=500),
            optimization_evolved_numeric_history={},
            optimization_evolved_categorical_fraction_history={},
        )


class TestOptimizationEvolutionPlotData(unittest.TestCase):
    """Implement TestOptimizationEvolutionPlotData behavior."""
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
        self.assertIn("scenario_id", spec["categorical_values"])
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
        )
        count = ui._record_optimization_individual_evolution(
            {"young": 3000.0, "family": "N1"},
            spec,
            category_counts,
            count,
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


if __name__ == "__main__":
    unittest.main()

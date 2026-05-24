"""Tests for the manufacturing-cost fitness term.

Role in runtime architecture:
    Verifies the per-sensor cost lookup, candidate cost helper, and the
    additive penalty wired into ``compute_fitness_score``.
Key collaborators:
    - ``robot_grasp.optimization.core.fitness``
    - ``robot_grasp.robotics.sensing.costs``
Invariants and safety constraints:
    - Default cost weight 0.0 must keep fitness identical to a run without
      the manufacturing-cost feature.
"""

import inspect
import unittest

from robot_grasp.optimization.core import defaults as opt_defaults
from robot_grasp.optimization.core.fitness import (
    candidate_manufacturing_cost,
    compute_fitness_score,
    resolve_fitness_weights,
)
from robot_grasp.robotics.sensing.costs import (
    SENSOR_FAMILY_COST_USD,
    TIP_MATERIAL_PROFILE_COST_USD,
    manufacturing_cost,
    sensor_family_cost,
    tip_material_profile_cost,
)


class _Source:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class TestManufacturingCostFitnessTerm(unittest.TestCase):
    def test_sensor_family_cost_known_and_unknown(self):
        for token, expected in SENSOR_FAMILY_COST_USD.items():
            self.assertEqual(sensor_family_cost(token), float(expected))
        self.assertGreater(sensor_family_cost("not-a-family"), max(SENSOR_FAMILY_COST_USD.values()))

    def test_total_manufacturing_cost_sums_components(self):
        total = manufacturing_cost("R1", "low", "human_touch")
        expected = SENSOR_FAMILY_COST_USD["R1"] + 75.0 + TIP_MATERIAL_PROFILE_COST_USD["human_touch"]
        self.assertEqual(total, expected)

    def test_tip_material_profile_cost_known_and_empty(self):
        self.assertEqual(tip_material_profile_cost("force_tracking"), TIP_MATERIAL_PROFILE_COST_USD["force_tracking"])
        self.assertEqual(tip_material_profile_cost(None), 0.0)

    def test_candidate_helper_uses_family_and_preset(self):
        candidate = {"family": "A2", "noise_quality_preset": "low"}
        self.assertEqual(candidate_manufacturing_cost(candidate), 140.0 + 75.0)

    def test_candidate_helper_uses_material_profile_when_present(self):
        candidate = {
            "family": "P1",
            "noise_quality_preset": "medium",
            "tip_material_profile": "soft_biomimetic",
        }
        self.assertEqual(candidate_manufacturing_cost(candidate), 12.0 + 25.0 + 28.0)

    def test_candidate_helper_falls_back_to_ideal(self):
        self.assertEqual(candidate_manufacturing_cost({}), 0.0 + 25.0)

    def test_resolve_weights_includes_cost(self):
        weights = resolve_fitness_weights(_Source())
        self.assertIn("cost", weights)
        self.assertEqual(
            weights["cost"],
            float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT),
        )

    def test_zero_weight_does_not_affect_fitness(self):
        weights = resolve_fitness_weights(_Source(optimization_fitness_cost_weight=0.0))
        fit_no_cost, _ = compute_fitness_score(
            [0.1], [0.0], [0.0], [0.0], [0.0], weights, manufacturing_cost_usd=0.0
        )
        fit_with_cost, _ = compute_fitness_score(
            [0.1], [0.0], [0.0], [0.0], [0.0], weights, manufacturing_cost_usd=500.0
        )
        self.assertAlmostEqual(fit_no_cost, fit_with_cost, places=10)

    def test_positive_weight_penalises_expensive_candidates(self):
        weights = resolve_fitness_weights(_Source(optimization_fitness_cost_weight=1.0))
        fit_cheap, met_cheap = compute_fitness_score(
            [0.0], [0.0], [0.0], [0.0], [0.0], weights, manufacturing_cost_usd=0.0
        )
        fit_pricey, met_pricey = compute_fitness_score(
            [0.0], [0.0], [0.0], [0.0], [0.0], weights, manufacturing_cost_usd=215.0
        )
        self.assertGreater(fit_cheap, fit_pricey)
        self.assertAlmostEqual(met_pricey["manufacturing_cost_usd"], 215.0)
        normalizer = float(opt_defaults.DEFAULT_OPTIMIZATION_FITNESS_MANUFACTURING_COST_NORMALIZER_USD)
        self.assertAlmostEqual(met_pricey["manufacturing_cost_normalized"], 215.0 / normalizer)


class TestLiveOptimizationCostWiring(unittest.TestCase):
    """Validate live evaluation paths pass candidate BOM cost into scoring."""

    def test_orchestration_polling_and_event_driven_score_with_candidate_cost(self):
        from robot_grasp.ui.dashboard.analysis.orchestration import OptimizationOrchestrationMixin

        polling_source = inspect.getsource(OptimizationOrchestrationMixin._evaluate_candidate_polling)
        event_source = inspect.getsource(OptimizationOrchestrationMixin._evaluate_candidate_event_driven)
        expected = "manufacturing_cost_usd=candidate_manufacturing_cost(candidate)"
        self.assertIn(expected, polling_source)
        self.assertIn(expected, event_source)


if __name__ == "__main__":
    unittest.main()

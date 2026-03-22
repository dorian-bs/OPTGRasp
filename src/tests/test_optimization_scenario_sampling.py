import random
import unittest

from robot_grasp.ui.dashboard.mixins.optimization import UIOptimizationMixin


class TestOptimizationScenarioSampling(unittest.TestCase):
    def test_sample_eval_scenario_id_uses_selected_pool(self):
        rng = random.Random(123)
        candidate = {"scenario_id": "manual_hold"}
        pool = ["manual_hold", "grip_pulses"]

        picks = [
            UIOptimizationMixin._sample_eval_scenario_id(candidate, pool, rng)
            for _ in range(20)
        ]

        self.assertTrue(all(p in set(pool) for p in picks))
        self.assertGreaterEqual(len(set(picks)), 2)

    def test_sample_eval_scenario_id_falls_back_to_candidate_when_pool_empty(self):
        rng = random.Random(7)
        candidate = {"scenario_id": "grip_pulses"}

        picked = UIOptimizationMixin._sample_eval_scenario_id(candidate, [], rng)

        self.assertEqual(picked, "grip_pulses")


if __name__ == "__main__":
    unittest.main()

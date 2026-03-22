import unittest

from robot_grasp.ui.dashboard.mixins.optimization import UIOptimizationMixin


class TestOptimizationScenarioSampling(unittest.TestCase):
    def test_evaluation_scenario_sequence_uses_selected_pool_in_order(self):
        candidate = {"scenario_id": "lift_cycle"}
        pool = ["manual_hold", "grip_pulses", "manual_hold", "squeeze_hold"]

        sequence = UIOptimizationMixin._evaluation_scenario_sequence(candidate, pool)

        self.assertEqual(sequence, ["manual_hold", "grip_pulses", "squeeze_hold"])

    def test_evaluation_scenario_sequence_falls_back_to_candidate_when_pool_empty(self):
        candidate = {"scenario_id": "grip_pulses"}

        sequence = UIOptimizationMixin._evaluation_scenario_sequence(candidate, [])

        self.assertEqual(sequence, ["grip_pulses"])


if __name__ == "__main__":
    unittest.main()

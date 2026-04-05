"""Regression and contract coverage for tests.test_optimization_scenario_sampling.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
import threading
from unittest import mock

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin


class TestOptimizationScenarioSampling(unittest.TestCase):
    """Implement TestOptimizationScenarioSampling behavior."""
    def test_evaluation_scenario_sequence_uses_selected_pool_in_order(self):
        """Validate evaluation scenario sequence uses selected pool in order."""
        candidate = {"scenario_id": "lift_cycle"}
        pool = ["manual_hold", "grip_pulses", "manual_hold", "squeeze_hold"]

        sequence = UIOptimizationMixin._evaluation_scenario_sequence(candidate, pool)

        self.assertEqual(sequence, ["manual_hold", "grip_pulses", "squeeze_hold"])

    def test_evaluation_scenario_sequence_falls_back_to_candidate_when_pool_empty(self):
        """Validate evaluation scenario sequence falls back to candidate when pool empty."""
        candidate = {"scenario_id": "grip_pulses"}

        sequence = UIOptimizationMixin._evaluation_scenario_sequence(candidate, [])

        self.assertEqual(sequence, ["grip_pulses"])

    def test_evaluate_candidate_consumes_each_selected_scenario_once(self):
        """Validate evaluate candidate consumes each selected scenario once."""
        ui = _EvalDummyOptimization()
        candidate = {"scenario_id": "manual_hold"}
        scenario_pool = ["manual_hold", "grip_pulses", "squeeze_hold"]

        def _fake_sleep(seconds):
            with ui.state.lock:
                sim_t = float(ui.state.debug_info.get("sim_time_s", 0.0))
                ui.state.debug_info["sim_time_s"] = sim_t + max(0.05, float(seconds) * 25.0)

        with mock.patch("robot_grasp.ui.dashboard.analysis.optimization.time.sleep", side_effect=_fake_sleep):
            _fitness, _metrics = ui._evaluate_candidate(
                candidate,
                baseline_overrides={},
                scenario_pool=scenario_pool,
                rng=None,
            )

        self.assertEqual(ui.applied_scenarios, ["manual_hold", "grip_pulses", "squeeze_hold"])

class _EvalDummyState:
    def __init__(self):
        self.lock = threading.RLock()
        self.optimization_stop_requested = False
        self.debug_info = {
            "sim_time_s": 0.0,
            "target_force": 1.0,
            "smart_force": 1.0,
            "raw_force_peak": 1.0,
            "ideal_force": 1.0,
        }

class _EvalDummyOptimization(UIOptimizationMixin):
    def __init__(self):
        self.state = _EvalDummyState()
        self.optimization_use_noisy_measurement = True
        self.optimization_runtime_speed_scale = 10.0
        self.optimization_fitness_error_weight = 1.0
        self.optimization_fitness_ideal_input_similarity_weight = 0.0
        self.optimization_fitness_overshoot_weight = 0.0
        self.optimization_fitness_stability_weight = 0.0
        self.optimization_fitness_command_effort_weight = 0.0
        self.optimization_fitness_controller_compute_weight = 0.0
        self.optimization_fitness_noise_quality_weight = 0.0
        self.optimization_fitness_warmup_skip_s = 0.0
        self.applied_scenarios = []

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        _ = baseline_overrides
        _ = use_ui_reset
        with self.state.lock:
            self.state.debug_info = {
                "sim_time_s": 0.0,
                "target_force": 1.0,
                "smart_force": 1.0,
                "raw_force_peak": 1.0,
                "ideal_force": 1.0,
            }
        self.applied_scenarios.append(str(candidate.get("scenario_id", "")))

    @staticmethod
    def _scenario_duration_s(scenario_id):
        _ = scenario_id
        return 0.4

    def _scenario_eval_budget_s(self, scenario_id):
        _ = scenario_id
        return 1.2


if __name__ == "__main__":
    unittest.main()

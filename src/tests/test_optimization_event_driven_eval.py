"""Tests for event-driven candidate evaluation architecture.

Role in runtime architecture:
    Validates FitnessAccumulator, SharedState eval signaling, and
    dispatch routing between polling and event-driven evaluation paths.
Key collaborators:
    - `robot_grasp.optimization.fitness_accumulator.FitnessAccumulator`
    - `robot_grasp.ui.runtime.shared.state.SharedState`
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - FitnessAccumulator metric keys must match polling path output schema.
    - Event signaling must not leak state across evaluations.
"""

import threading
import unittest

from robot_grasp.optimization.fitness_accumulator import FitnessAccumulator
from robot_grasp.ui.runtime.shared.state import SharedState


class TestFitnessAccumulator(unittest.TestCase):
    """Validate FitnessAccumulator metric computation and warmup."""

    def test_empty_accumulator_returns_inf_metrics(self):
        acc = FitnessAccumulator()
        result = acc.summary()
        self.assertEqual(result["eval_sample_count"], 0)
        self.assertEqual(result["mean_abs_error"], float("inf"))
        self.assertEqual(result["std_abs_error"], float("inf"))

    def test_single_step_recording(self):
        acc = FitnessAccumulator()
        acc.record_step(
            measured_force=0.8,
            target_force=1.0,
            controller_output=0.5,
            ideal_force=0.9,
            elapsed_sim_time=0.0,
        )
        result = acc.summary()
        self.assertEqual(result["eval_sample_count"], 1)
        self.assertAlmostEqual(result["mean_abs_error"], 0.2, places=6)
        self.assertAlmostEqual(result["mean_abs_ideal_input_gap"], 0.1, places=6)
        self.assertAlmostEqual(result["mean_abs_command"], 0.5, places=6)
        self.assertAlmostEqual(result["mean_overshoot"], 0.0, places=6)

    def test_overshoot_detected(self):
        acc = FitnessAccumulator()
        acc.record_step(
            measured_force=1.5,
            target_force=1.0,
            controller_output=0.3,
            elapsed_sim_time=0.0,
        )
        result = acc.summary()
        self.assertGreater(result["mean_overshoot"], 0.0)

    def test_warmup_skips_early_samples(self):
        acc = FitnessAccumulator(warmup_sim_time=0.5)
        # Samples during warmup should be skipped
        acc.record_step(measured_force=10.0, target_force=1.0, controller_output=1.0, elapsed_sim_time=0.1)
        acc.record_step(measured_force=10.0, target_force=1.0, controller_output=1.0, elapsed_sim_time=0.3)
        self.assertEqual(acc.step_count, 0)
        # Sample after warmup should be recorded
        acc.record_step(measured_force=1.0, target_force=1.0, controller_output=0.1, elapsed_sim_time=0.6)
        self.assertEqual(acc.step_count, 1)
        result = acc.summary()
        self.assertAlmostEqual(result["mean_abs_error"], 0.0, places=6)

    def test_multiple_steps_averaging(self):
        acc = FitnessAccumulator()
        acc.record_step(measured_force=0.8, target_force=1.0, controller_output=0.5, elapsed_sim_time=0.0)
        acc.record_step(measured_force=1.4, target_force=1.0, controller_output=0.3, elapsed_sim_time=0.1)
        result = acc.summary()
        self.assertEqual(result["eval_sample_count"], 2)
        # |0.8-1.0|=0.2, |1.4-1.0|=0.4 → mean=0.3
        self.assertAlmostEqual(result["mean_abs_error"], 0.3, places=6)
        self.assertGreater(result["std_abs_error"], 0.0)

    def test_metric_keys_match_polling_path(self):
        """Verify all required keys are present in summary output."""
        acc = FitnessAccumulator()
        acc.record_step(measured_force=1.0, target_force=1.0, controller_output=0.1, elapsed_sim_time=0.0)
        result = acc.summary()
        required_keys = {
            "mean_abs_error",
            "std_abs_error",
            "mean_abs_ideal_input_gap",
            "mean_overshoot",
            "mean_abs_command",
            "mean_controller_compute_ms",
            "eval_sample_count",
        }
        self.assertTrue(required_keys.issubset(set(result.keys())))


class TestSharedStateEvalSignaling(unittest.TestCase):
    """Validate SharedState eval target install/clear/check lifecycle."""

    def test_no_eval_target_returns_none(self):
        state = SharedState(headless=True)
        acc, reached = state.check_eval_target(1.0)
        self.assertIsNone(acc)
        self.assertFalse(reached)

    def test_start_eval_and_check_before_target(self):
        state = SharedState(headless=True)
        acc = FitnessAccumulator()
        event = threading.Event()
        state.start_eval(2.0, acc, event)
        result_acc, reached = state.check_eval_target(0.5)
        self.assertIs(result_acc, acc)
        self.assertFalse(reached)

    def test_start_eval_and_check_at_target(self):
        state = SharedState(headless=True)
        acc = FitnessAccumulator()
        event = threading.Event()
        state.start_eval(2.0, acc, event)
        # First call sets sim_start
        state.check_eval_target(0.0)
        # Now elapsed = 2.5 - 0.0 = 2.5 >= 2.0
        result_acc, reached = state.check_eval_target(2.5)
        self.assertIs(result_acc, acc)
        self.assertTrue(reached)

    def test_clear_eval_removes_target(self):
        state = SharedState(headless=True)
        acc = FitnessAccumulator()
        event = threading.Event()
        state.start_eval(1.0, acc, event)
        state.clear_eval()
        result_acc, reached = state.check_eval_target(5.0)
        self.assertIsNone(result_acc)
        self.assertFalse(reached)

    def test_eval_sim_start_tracks_first_call(self):
        state = SharedState(headless=True)
        acc = FitnessAccumulator()
        event = threading.Event()
        state.start_eval(1.0, acc, event)
        # First check at sim_time=10.0 sets sim_start=10.0
        state.check_eval_target(10.0)
        self.assertAlmostEqual(state._eval_sim_start, 10.0)
        # So we need to reach sim_time=11.0 for elapsed=1.0
        _, reached = state.check_eval_target(10.5)
        self.assertFalse(reached)
        _, reached = state.check_eval_target(11.0)
        self.assertTrue(reached)

    def test_check_eval_target_uses_shared_lock(self):
        """Eval checks must share the same lock discipline as start/clear."""

        class _ProbeLock:
            def __init__(self):
                self.enter_count = 0
                self.depth = 0

            def __enter__(self):
                self.enter_count += 1
                self.depth += 1
                return self

            def __exit__(self, exc_type, exc, tb):
                self.depth -= 1
                return False

        state = SharedState(headless=True)
        probe_lock = _ProbeLock()
        state.lock = probe_lock
        acc = FitnessAccumulator()
        event = threading.Event()

        state.start_eval(1.0, acc, event)
        state.check_eval_target(0.0)

        self.assertGreaterEqual(probe_lock.enter_count, 2)
        self.assertEqual(probe_lock.depth, 0)


class TestEvaluationDispatchRouting(unittest.TestCase):
    """Validate _evaluate_candidate routes to correct implementation."""

    def test_headless_state_routes_to_event_driven(self):
        """Headless SharedState should trigger the event-driven path."""
        from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin

        class _Probe(UIOptimizationMixin):
            def __init__(self):
                self.state = SharedState(headless=True)
                self._routed_to = None

            def _evaluate_candidate_polling(self, *args, **kwargs):
                self._routed_to = "polling"
                return 0.0, {}

            def _evaluate_candidate_event_driven(self, *args, **kwargs):
                self._routed_to = "event_driven"
                return 0.0, {}

        probe = _Probe()
        probe._evaluate_candidate({}, {})
        self.assertEqual(probe._routed_to, "event_driven")

    def test_ui_state_routes_to_polling(self):
        """Non-headless SharedState should keep the polling path."""
        from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin

        class _Probe(UIOptimizationMixin):
            def __init__(self):
                self.state = SharedState(headless=False)
                self._routed_to = None

            def _evaluate_candidate_polling(self, *args, **kwargs):
                self._routed_to = "polling"
                return 0.0, {}

            def _evaluate_candidate_event_driven(self, *args, **kwargs):
                self._routed_to = "event_driven"
                return 0.0, {}

        probe = _Probe()
        probe._evaluate_candidate({}, {})
        self.assertEqual(probe._routed_to, "polling")


if __name__ == "__main__":
    unittest.main()

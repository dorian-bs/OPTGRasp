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
import time
from unittest import mock

import pytest

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin
from robot_grasp.ui.dashboard.analysis.orchestration import OptimizationOrchestrationMixin

from _test_helpers import DummyState, BaseDummyOptimization


class TestOptimizationScenarioSampling(unittest.TestCase):
    """Validate scenario pool consumption and stale-sample rejection during evaluation."""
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

    @pytest.mark.slow
    def test_evaluate_candidate_consumes_each_selected_scenario_once(self):
        """Validate evaluate candidate consumes each selected scenario once."""
        ui = _EvalDummyOptimization()
        candidate = {"scenario_id": "manual_hold"}
        scenario_pool = ["manual_hold", "grip_pulses", "squeeze_hold"]

        def _fake_sleep(seconds):
            with ui.state.lock:
                sim_t = float(ui.state.debug_info.get("sim_time_s", 0.0))
                ui.state.debug_info["sim_time_s"] = sim_t + max(0.05, float(seconds) * 25.0)

        with mock.patch("robot_grasp.ui.dashboard.analysis.orchestration.time.sleep", side_effect=_fake_sleep):
            _fitness, _metrics = ui._evaluate_candidate(
                candidate,
                baseline_overrides={},
                scenario_pool=scenario_pool,
                rng=None,
            )

        self.assertEqual(ui.applied_scenarios, ["manual_hold", "grip_pulses", "squeeze_hold"])

    @pytest.mark.slow
    def test_polling_eval_anchors_timing_after_reset_debug_seq(self):
        """Validate polling evaluator ignores stale pre-reset telemetry samples."""
        ui = _StaleFirstSampleOptimization()

        _fitness, metrics = ui._evaluate_candidate(
            {"scenario_id": "manual_hold"},
            baseline_overrides={},
            scenario_pool=["manual_hold"],
            rng=None,
        )

        self.assertEqual(int(metrics.get("scenario_rollovers", -1)), 0)
        self.assertGreater(float(metrics.get("eval_sim_covered_s", 0.0)), 0.95)

class _EvalDummyOptimization(BaseDummyOptimization):
    def __init__(self):
        super().__init__()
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


class _StaleFirstSampleOptimization(BaseDummyOptimization):
    def __init__(self):
        super().__init__(
            state=DummyState(
                lock=threading.RLock(),
                optimization_stop_requested=False,
                optimization_debug_update_seq=0,
                optimization_debug_update_event=threading.Event(),
                debug_info={
                    "sim_time_s": 0.0,
                    "target_force": 1.0,
                    "smart_force": 1.0,
                    "raw_force_peak": 1.0,
                    "ideal_force": 1.0,
                    "grip_cmd": 0.1,
                },
            ),
            optimization_runtime_speed_scale=15.0,
        )

    def _optimization_external_stop_requested(self):
        return False

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        _ = candidate
        _ = baseline_overrides
        _ = use_ui_reset

        # Stale sample: published immediately around reset handoff.
        with self.state.lock:
            self.state.debug_info = {
                "sim_time_s": 12.0,
                "target_force": 1.0,
                "smart_force": 1.0,
                "raw_force_peak": 1.0,
                "ideal_force": 1.0,
                "grip_cmd": 0.1,
            }
            self.state.optimization_debug_update_seq += 1

        debug_event = self.state.optimization_debug_update_event

        def _publish_post_reset_series():
            # Delay to force stale sample to be seen first if timing gate is absent.
            time.sleep(0.02)
            for sim_t in (0.0, 0.25, 0.50, 0.75, 1.00):
                with self.state.lock:
                    self.state.debug_info = {
                        "sim_time_s": float(sim_t),
                        "target_force": 1.0,
                        "smart_force": 1.0,
                        "raw_force_peak": 1.0,
                        "ideal_force": 1.0,
                        "grip_cmd": 0.1,
                    }
                    self.state.optimization_debug_update_seq += 1
                debug_event.set()
                time.sleep(0.005)

        threading.Thread(target=_publish_post_reset_series, daemon=True).start()

    def _wait_for_optimization_runtime_reset(self, timeout_s=12.0):
        _ = timeout_s
        return True

    @staticmethod
    def _optimization_segment_wall_timeout_s(sub_segment_duration, speed_scale):
        _ = sub_segment_duration
        _ = speed_scale
        return 0.2


class TestPositionScenariosFilteredFromPool(unittest.TestCase):
    """Position trajectory scenarios must not enter the optimization scenario pool."""

    def _make_orchestrator(self, raw_text):
        instance = OptimizationOrchestrationMixin.__new__(OptimizationOrchestrationMixin)
        instance.state = DummyState(scenario_id="manual_hold")
        instance.optimization_scenarios_text = raw_text
        return instance

    def test_position_scenarios_excluded_from_selected_ids(self):
        ui = self._make_orchestrator("")
        selected = OptimizationOrchestrationMixin._selected_scenario_ids(
            ui, "manual_hold,position_triangular,position_smoothstep,grip_pulses"
        )
        self.assertNotIn("position_triangular", selected)
        self.assertNotIn("position_smoothstep", selected)
        self.assertIn("manual_hold", selected)
        self.assertIn("grip_pulses", selected)

    def test_no_default_variant_also_filters_positions(self):
        ui = self._make_orchestrator("")
        selected = OptimizationOrchestrationMixin._selected_scenario_ids_from_text_no_default(
            ui, "position_triangular,manual_hold"
        )
        self.assertNotIn("position_triangular", selected)
        self.assertIn("manual_hold", selected)


if __name__ == "__main__":
    unittest.main()

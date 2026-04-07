"""Regression tests for optimization fitness component weighting behavior.

Role in runtime architecture:
    Verifies that optimization scoring components contribute expected penalties
    and rewards during candidate evaluation.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Keep fitness components deterministic under fixed synthetic inputs.
    - Preserve explicit weighting semantics for overshoot and ideal-input gaps.
"""

import threading
import unittest
from unittest import mock

import pytest

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin

from _test_helpers import DummyState


class _FitnessDummy(UIOptimizationMixin):
    def __init__(self, debug_payload):
        self.state = DummyState(
            lock=threading.RLock(),
            optimization_stop_requested=False,
            debug_info={
                "sim_time_s": 0.0,
                "target_force": 1.0,
                "smart_force": 1.0,
                "ideal_force": 1.0,
                "raw_force_peak": 0.0,
                "grip_cmd": 0.0,
                "runtime_perf": {"stage_avg_ms": {"controller_advance": 0.0}},
            },
        )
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
        self._debug_payload = dict(debug_payload)

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        _ = candidate
        _ = baseline_overrides
        _ = use_ui_reset
        with self.state.lock:
            self.state.debug_info = {
                "sim_time_s": 0.0,
                "target_force": float(self._debug_payload.get("target_force", 1.0)),
                "smart_force": float(self._debug_payload.get("smart_force", 1.0)),
                "ideal_force": float(self._debug_payload.get("ideal_force", 1.0)),
                "raw_force_peak": float(self._debug_payload.get("raw_force_peak", 0.0)),
                "grip_cmd": float(self._debug_payload.get("grip_cmd", 0.0)),
                "runtime_perf": {
                    "stage_avg_ms": {
                        "controller_advance": float(self._debug_payload.get("controller_compute_ms", 0.0))
                    }
                },
            }

    @staticmethod
    def _scenario_duration_s(scenario_id):
        _ = scenario_id
        return 1.0

    def _scenario_eval_budget_s(self, scenario_id):
        _ = scenario_id
        return 1.0


@pytest.mark.slow
class TestOptimizationFitnessComponents(unittest.TestCase):
    """Validate regression behavior of individual optimization fitness terms."""

    @staticmethod
    def _run_eval(ui):
        candidate = {"scenario_id": "manual_hold"}

        def _fake_sleep(seconds):
            with ui.state.lock:
                sim_t = float(ui.state.debug_info.get("sim_time_s", 0.0))
                ui.state.debug_info["sim_time_s"] = sim_t + max(0.05, float(seconds) * 25.0)

        with mock.patch("robot_grasp.ui.dashboard.analysis.optimization.time.sleep", side_effect=_fake_sleep):
            fitness, metrics = ui._evaluate_candidate(
                candidate,
                baseline_overrides={},
                scenario_pool=["manual_hold"],
                rng=None,
            )
        return float(fitness), dict(metrics or {})

    def test_peak_force_no_longer_affects_fitness(self):
        """Validate peak-force telemetry does not directly alter total fitness."""

        low_peak = _FitnessDummy({"target_force": 1.0, "smart_force": 1.0, "ideal_force": 1.0, "raw_force_peak": 0.0})
        high_peak = _FitnessDummy({"target_force": 1.0, "smart_force": 1.0, "ideal_force": 1.0, "raw_force_peak": 99.0})

        fit_low, _ = self._run_eval(low_peak)
        fit_high, _ = self._run_eval(high_peak)

        self.assertAlmostEqual(fit_low, fit_high, places=8)

    def test_ideal_input_similarity_penalizes_gap(self):
        """Validate ideal-input mismatch reduces fitness when weighted."""

        aligned = _FitnessDummy({"target_force": 1.0, "smart_force": 1.0, "ideal_force": 1.0})
        misaligned = _FitnessDummy({"target_force": 1.0, "smart_force": 1.0, "ideal_force": 0.3})
        aligned.optimization_fitness_error_weight = 0.0
        misaligned.optimization_fitness_error_weight = 0.0
        aligned.optimization_fitness_ideal_input_similarity_weight = 1.0
        misaligned.optimization_fitness_ideal_input_similarity_weight = 1.0

        fit_aligned, metrics_aligned = self._run_eval(aligned)
        fit_misaligned, metrics_misaligned = self._run_eval(misaligned)

        self.assertGreater(fit_aligned, fit_misaligned)
        self.assertLess(metrics_aligned.get("mean_abs_ideal_input_gap", 1.0), metrics_misaligned.get("mean_abs_ideal_input_gap", 0.0))

    def test_overshoot_penalizes_excess_force(self):
        """Validate overshoot terms penalize excess measured force."""

        nominal = _FitnessDummy({"target_force": 1.0, "smart_force": 1.0, "ideal_force": 1.0})
        overshoot = _FitnessDummy({"target_force": 1.0, "smart_force": 1.7, "ideal_force": 1.7})
        nominal.optimization_fitness_error_weight = 0.0
        overshoot.optimization_fitness_error_weight = 0.0
        nominal.optimization_fitness_overshoot_weight = 1.0
        overshoot.optimization_fitness_overshoot_weight = 1.0

        fit_nominal, metrics_nominal = self._run_eval(nominal)
        fit_overshoot, metrics_overshoot = self._run_eval(overshoot)

        self.assertGreater(fit_nominal, fit_overshoot)
        self.assertLess(metrics_nominal.get("mean_overshoot", 1.0), metrics_overshoot.get("mean_overshoot", 0.0))

    def test_controller_compute_weight_penalizes_expensive_settings(self):
        """Validate controller compute-time penalty lowers fitness when weighted."""

        low_compute = _FitnessDummy(
            {
                "target_force": 1.0,
                "smart_force": 1.0,
                "ideal_force": 1.0,
                "controller_compute_ms": 0.20,
            }
        )
        high_compute = _FitnessDummy(
            {
                "target_force": 1.0,
                "smart_force": 1.0,
                "ideal_force": 1.0,
                "controller_compute_ms": 2.00,
            }
        )
        low_compute.optimization_fitness_error_weight = 0.0
        high_compute.optimization_fitness_error_weight = 0.0
        low_compute.optimization_fitness_controller_compute_weight = 1.0
        high_compute.optimization_fitness_controller_compute_weight = 1.0

        fit_low, metrics_low = self._run_eval(low_compute)
        fit_high, metrics_high = self._run_eval(high_compute)

        self.assertGreater(fit_low, fit_high)
        self.assertLess(
            metrics_low.get("mean_controller_compute_ms", 1.0),
            metrics_high.get("mean_controller_compute_ms", 0.0),
        )

    def test_candidate_metrics_expose_wall_time_signals(self):
        """Validate candidate evaluation metrics include wall-time observability fields."""

        ui = _FitnessDummy(
            {
                "target_force": 1.0,
                "smart_force": 1.0,
                "ideal_force": 1.0,
                "controller_compute_ms": 0.25,
            }
        )

        _, metrics = self._run_eval(ui)

        self.assertIn("eval_wall_s", metrics)
        self.assertIn("eval_wall_per_sim_s", metrics)
        self.assertIn("eval_sample_count", metrics)
        self.assertGreaterEqual(float(metrics.get("eval_wall_s", -1.0)), 0.0)
        self.assertGreaterEqual(float(metrics.get("eval_wall_per_sim_s", -1.0)), 0.0)
        self.assertGreater(int(metrics.get("eval_sample_count", 0)), 0)


if __name__ == "__main__":
    unittest.main()

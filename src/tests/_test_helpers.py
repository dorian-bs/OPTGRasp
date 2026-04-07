"""Shared test fixtures for OPT test suite."""

import threading

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin


class DummyState:
    """Configurable mock SharedState for tests.

    Accepts any keyword arguments and sets them as attributes.
    Always provides a threading.Lock at self.lock unless overridden
    via the ``lock`` keyword argument.
    """

    def __init__(self, **kwargs):
        self.lock = threading.Lock()
        for key, value in kwargs.items():
            setattr(self, key, value)


class BaseDummyOptimization(UIOptimizationMixin):
    """Base test double for UIOptimizationMixin with default fitness weights.

    Subclasses override ``_apply_candidate_to_runtime``, ``_scenario_duration_s``,
    or ``_scenario_eval_budget_s`` as needed.
    """

    def __init__(self, state=None, **overrides):
        if state is None:
            state = DummyState(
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
        self.state = state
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
        for key, value in overrides.items():
            setattr(self, key, value)

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        pass

    @staticmethod
    def _scenario_duration_s(scenario_id):
        _ = scenario_id
        return 1.0

    def _scenario_eval_budget_s(self, scenario_id):
        _ = scenario_id
        return 1.0

"""Inline fitness accumulation for event-driven candidate evaluation.

Role in runtime architecture:
    Collects per-step force/control metrics in the physics thread and
    computes summary statistics consumed by optimization scoring.
Key collaborators:
    - `robot_grasp.ui.runtime.physics.thread.PhysicsThread`
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Written only by PhysicsThread; read only after done_event is set.
    - No lock needed — producer-consumer with Event as memory barrier.
"""

import numpy as np


class FitnessAccumulator:
    """Accumulates per-step fitness metrics inline in the physics thread.

    Written only by PhysicsThread. Read only after done_event is set.
    No lock needed — producer-consumer with Event as barrier.
    """

    __slots__ = (
        "force_errors",
        "ideal_input_gaps",
        "overshoots",
        "command_efforts",
        "controller_compute_ms_values",
        "step_count",
        "_warmup_sim_time",
    )

    def __init__(self, warmup_sim_time=0.0):
        self.force_errors = []
        self.ideal_input_gaps = []
        self.overshoots = []
        self.command_efforts = []
        self.controller_compute_ms_values = []
        self.step_count = 0
        self._warmup_sim_time = float(warmup_sim_time)

    def record_step(
        self,
        measured_force,
        target_force,
        controller_output,
        ideal_force=None,
        controller_compute_ms=0.0,
        elapsed_sim_time=0.0,
    ):
        """Record one physics step of fitness data.

        Samples during warmup (elapsed_sim_time < warmup threshold) are
        skipped to match the polling path's warmup behavior.
        """
        if float(elapsed_sim_time) < self._warmup_sim_time:
            return
        measured = float(measured_force)
        target = float(target_force)
        ideal = float(ideal_force) if ideal_force is not None else None
        grip = abs(float(controller_output))

        self.force_errors.append(abs(target - measured))
        if ideal is not None:
            self.ideal_input_gaps.append(abs(ideal - measured))
        self.overshoots.append(max(0.0, abs(measured) - abs(target)))
        self.command_efforts.append(grip)
        self.controller_compute_ms_values.append(float(controller_compute_ms))
        self.step_count += 1

    def summary(self):
        """Compute summary fitness metrics from accumulated data.

        Returns dict with keys matching the polling path's metrics contract:
        mean_abs_error, std_abs_error, mean_abs_ideal_input_gap,
        mean_overshoot, mean_abs_command, mean_controller_compute_ms.
        """
        if self.step_count == 0:
            return {
                "mean_abs_error": float("inf"),
                "mean_abs_ideal_input_gap": float("inf"),
                "mean_overshoot": float("inf"),
                "std_abs_error": float("inf"),
                "mean_abs_command": float("inf"),
                "mean_controller_compute_ms": float("inf"),
                "mean_abs_consecutive_diff": float("inf"),
                "eval_sample_count": 0,
            }
        errors = np.array(self.force_errors)
        result = {
            "mean_abs_error": float(np.mean(errors)),
            "std_abs_error": float(np.std(errors)) if len(errors) > 1 else 0.0,
            "mean_abs_ideal_input_gap": float(np.mean(self.ideal_input_gaps)) if self.ideal_input_gaps else 0.0,
            "mean_overshoot": float(np.mean(self.overshoots)) if self.overshoots else 0.0,
            "mean_abs_command": float(np.mean(self.command_efforts)) if self.command_efforts else 0.0,
            "mean_controller_compute_ms": float(np.mean(self.controller_compute_ms_values)) if self.controller_compute_ms_values else 0.0,
            "mean_abs_consecutive_diff": float(np.mean(np.abs(np.diff(errors)))) if len(errors) > 1 else 0.0,
            "eval_sample_count": int(self.step_count),
        }
        return result

"""Objective scoring primitives for co-design evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ObjectiveWeights:
    """Per-objective scalar weights for weighted-sum score aggregation."""

    information_gain: float = 1.0
    task_performance: float = 1.0
    robustness: float = 1.0
    hardware_cost: float = 1.0


@dataclass(frozen=True)
class ObjectiveScore:
    """Container for decomposed objective terms of a candidate design."""

    information_gain: float
    task_performance: float
    robustness: float
    hardware_cost: float

    def weighted_sum(self, weights: ObjectiveWeights) -> float:
        """Compute weighted objective sum with hardware cost treated as penalty."""

        return (
            float(self.information_gain) * float(weights.information_gain)
            + float(self.task_performance) * float(weights.task_performance)
            + float(self.robustness) * float(weights.robustness)
            - float(self.hardware_cost) * float(weights.hardware_cost)
        )

    def as_dict(self) -> Dict[str, float]:
        """Return objective terms as JSON-serializable dictionary."""

        return {
            "information_gain": float(self.information_gain),
            "task_performance": float(self.task_performance),
            "robustness": float(self.robustness),
            "hardware_cost": float(self.hardware_cost),
        }

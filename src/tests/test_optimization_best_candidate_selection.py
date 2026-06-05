"""Regression tests for optimization best-candidate end-of-run selection.

Role in runtime architecture:
    Validate deterministic best-candidate resolution used when optimization
    applies the final solution to manual runtime state.
Key collaborators:
    - ``robot_grasp.ui.dashboard.analysis.orchestration.OptimizationOrchestrationMixin``
Invariants and safety constraints:
    - Always select the highest-fitness candidate across tracking sources.
    - Treat NaN/non-finite fitness as invalid and never prefer it over finite values.
"""

import unittest

from robot_grasp.ui.dashboard.analysis.orchestration import (
    OptimizationOrchestrationMixin,
)


class TestOptimizationBestCandidateSelection(unittest.TestCase):
    """Validate cross-source best-candidate resolution semantics."""

    def test_select_best_candidate_prefers_highest_fitness_across_sources(self):
        """Select candidate with highest fitness even when ranked list is stale."""
        ranked_candidates = [
            {
                "candidate": {"scenario_id": "manual_hold", "family": "ideal"},
                "fitness": 1.25,
                "generation": 1,
            }
        ]
        global_best_row = {
            "candidate": {"scenario_id": "grip_pulses", "family": "N1"},
            "fitness": 2.00,
            "generation": 3,
        }
        global_scored_heap = [
            (1.50, 0, {"candidate": {"scenario_id": "squeeze_hold", "family": "N1"}, "fitness": 1.50, "generation": 2}),
            (2.20, 1, {"candidate": {"scenario_id": "lift_cycle", "family": "ideal"}, "fitness": 2.20, "generation": 4}),
        ]

        selected = OptimizationOrchestrationMixin._select_best_candidate_for_runtime_apply(
            ranked_candidates,
            global_best_row,
            global_scored_heap,
        )

        self.assertEqual(str(selected.get("source")), "heap")
        self.assertAlmostEqual(float(selected.get("fitness", float("-inf"))), 2.20, places=8)
        self.assertEqual(
            str((selected.get("candidate") or {}).get("scenario_id", "")),
            "lift_cycle",
        )

    def test_select_best_candidate_ignores_nan_fitness(self):
        """Ignore non-finite fitness values when selecting final candidate."""
        ranked_candidates = [
            {
                "candidate": {"scenario_id": "manual_hold", "family": "ideal"},
                "fitness": float("nan"),
                "generation": 1,
            }
        ]
        global_best_row = {
            "candidate": {"scenario_id": "grip_pulses", "family": "N1"},
            "fitness": 1.80,
            "generation": 2,
        }
        global_scored_heap = [
            (float("nan"), 0, {"candidate": {"scenario_id": "squeeze_hold", "family": "N1"}, "fitness": float("nan"), "generation": 3}),
        ]

        selected = OptimizationOrchestrationMixin._select_best_candidate_for_runtime_apply(
            ranked_candidates,
            global_best_row,
            global_scored_heap,
        )

        self.assertEqual(str(selected.get("source")), "global_snapshot")
        self.assertAlmostEqual(float(selected.get("fitness", float("-inf"))), 1.80, places=8)
        self.assertEqual(
            str((selected.get("candidate") or {}).get("scenario_id", "")),
            "grip_pulses",
        )


if __name__ == "__main__":
    unittest.main()

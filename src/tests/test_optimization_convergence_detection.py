"""Tests for CMA-ES convergence detection and early stopping.

Role in runtime architecture:
    Validates convergence detection logic including fitness stagnation
    tracking, minimum generation enforcement, covariance health gating,
    and correct early-stop signalling.
Key collaborators:
    - ``robot_grasp.optimization.core.engine.ConvergenceDetector``
    - ``robot_grasp.optimization.core.evolution.covariance_condition_number``
Invariants and safety constraints:
    - Tests encode deterministic contracts as explicit assertions.
    - No timing-dependent or nondeterministic assertions.
"""

import unittest

import numpy as np

from robot_grasp.optimization.core.engine import (
    ConvergenceDetector,
    CONVERGENCE_FITNESS_TOLERANCE,
    CONVERGENCE_MAX_CONDITION_NUMBER,
    CONVERGENCE_MIN_GENERATIONS,
    CONVERGENCE_PATIENCE,
)
from robot_grasp.optimization.core.evolution import covariance_condition_number


class TestEarlyStopTriggersOnFlatFitness(unittest.TestCase):
    """Early stop fires when fitness plateaus for patience consecutive gens."""

    def test_flat_fitness_triggers_early_stop(self):
        """Flat fitness for patience gens after min_generations triggers stop."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=3,
            max_condition_number=1e12,
            min_generations=5,
        )
        # Ramp up fitness for min_generations to establish history.
        for gen in range(6):
            result = detector.update(gen, float(gen) * 0.1)
            self.assertFalse(result, f"Should not stop at generation {gen}")

        # Now feed flat fitness for patience=3 generations.
        # The detector needs patience consecutive stagnant generations.
        flat_value = 0.5
        # gen=6: history has gen-3 = gen 3 value = 0.3, delta = |0.5-0.3| = 0.2 > 1e-4
        result = detector.update(6, flat_value)
        self.assertFalse(result)

        # gen=7: delta from gen 4 = 0.4, |0.5-0.4| = 0.1 > 1e-4
        result = detector.update(7, flat_value)
        self.assertFalse(result)

        # gen=8: delta from gen 5 = 0.5, |0.5-0.5| = 0.0 < 1e-4 => stagnant=1
        result = detector.update(8, flat_value)
        self.assertFalse(result)

        # gen=9: delta from gen 6 = 0.5, |0.5-0.5| = 0.0 < 1e-4 => stagnant=2
        result = detector.update(9, flat_value)
        self.assertFalse(result)

        # gen=10: delta from gen 7 = 0.5, |0.5-0.5| = 0.0 < 1e-4 => stagnant=3 == patience
        result = detector.update(10, flat_value)
        self.assertTrue(result, "Should trigger early stop after 3 stagnant generations")

    def test_stagnant_streak_tracks_correctly(self):
        """Stagnant streak property reflects consecutive stagnant count."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=5,
            min_generations=0,
        )
        # Feed enough history then flat values.
        for gen in range(6):
            detector.update(gen, 1.0)
        # After 6 identical values with window=5:
        # gen 5: past=gen0=1.0, current=1.0, delta=0 => stagnant
        # stagnant_streak should be > 0
        self.assertGreater(detector.stagnant_streak, 0)


class TestEarlyStopRespectsMinGenerations(unittest.TestCase):
    """Early stop must not fire before min_generations have elapsed."""

    def test_no_stop_before_min_generations(self):
        """Even with flat fitness, early stop is blocked before min_generations."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=2,
            min_generations=20,
        )
        # Feed completely flat fitness for 19 generations.
        for gen in range(20):
            result = detector.update(gen, 1.0)
            self.assertFalse(result, f"Should not stop before min_generations (gen={gen})")

    def test_stop_eligible_at_min_generations(self):
        """After min_generations, flat fitness triggers correctly."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=2,
            min_generations=5,
            max_condition_number=1e12,
        )
        # Build enough history: need min_generations + patience + window buffer.
        for gen in range(12):
            result = detector.update(gen, 1.0)
        # At some point after min_generations with constant fitness, stop fires.
        # Given patience=2, window=2, and all values identical:
        # gen 5 is first eligible, past=gen3=1.0, delta=0 => stagnant=1
        # gen 6: past=gen4=1.0, delta=0 => stagnant=2 == patience => stop
        # The result at gen=11 should definitely be True.
        self.assertTrue(result, "Should have triggered after min_generations with flat fitness")


class TestEarlyStopBlockedByDegenerateCovariance(unittest.TestCase):
    """Early stop must not fire when covariance is degenerate."""

    def test_degenerate_covariance_blocks_early_stop(self):
        """High condition number in CMA state prevents early stopping."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=2,
            min_generations=0,
            max_condition_number=1e6,
        )
        # Build a degenerate covariance matrix with high condition number.
        degenerate_cov = np.diag([1e8, 1e-4])
        kappa = covariance_condition_number(degenerate_cov)
        self.assertGreater(kappa, 1e6, "Test covariance should be degenerate")

        cma_state = {"cov": degenerate_cov}

        # Feed flat fitness for many generations.
        for gen in range(20):
            result = detector.update(gen, 1.0, cma_state=cma_state)
            self.assertFalse(result, f"Should not stop with degenerate covariance (gen={gen})")

    def test_healthy_covariance_allows_early_stop(self):
        """Low condition number allows early stop when fitness is flat."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=2,
            min_generations=0,
            max_condition_number=1e6,
        )
        healthy_cov = np.eye(3)
        kappa = covariance_condition_number(healthy_cov)
        self.assertLess(kappa, 1e6, "Identity matrix should have kappa=1")

        cma_state = {"cov": healthy_cov}

        stopped = False
        for gen in range(20):
            result = detector.update(gen, 1.0, cma_state=cma_state)
            if result:
                stopped = True
                break
        self.assertTrue(stopped, "Should have triggered early stop with healthy covariance")

    def test_none_cma_state_treated_as_passing(self):
        """When cma_state is None, covariance check passes by default."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=2,
            min_generations=0,
            max_condition_number=1e6,
        )
        stopped = False
        for gen in range(20):
            result = detector.update(gen, 1.0, cma_state=None)
            if result:
                stopped = True
                break
        self.assertTrue(stopped, "Should have triggered early stop with None cma_state")


class TestNoEarlyStopWhenFitnessImproving(unittest.TestCase):
    """No early stop when fitness is continuously improving."""

    def test_monotone_improving_fitness_never_stops(self):
        """Monotonically improving fitness prevents early stop indefinitely."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=3,
            min_generations=0,
        )
        for gen in range(100):
            # Each generation improves by 0.01 — well above tolerance.
            result = detector.update(gen, float(gen) * 0.01)
            self.assertFalse(result, f"Should not stop with improving fitness (gen={gen})")

    def test_intermittent_improvement_resets_streak(self):
        """A single improvement resets the stagnant streak."""
        detector = ConvergenceDetector(
            fitness_tolerance=1e-4,
            patience=3,
            min_generations=0,
            max_condition_number=1e12,
        )
        # Feed flat values to build streak.
        for gen in range(10):
            detector.update(gen, 1.0)
        # Streak should be building. Now inject an improvement.
        detector.update(10, 2.0)
        self.assertEqual(detector.stagnant_streak, 0, "Improvement should reset stagnant streak")


class TestCovarianceConditionNumber(unittest.TestCase):
    """Unit tests for covariance_condition_number helper."""

    def test_identity_matrix_has_kappa_one(self):
        """Identity matrix has condition number 1."""
        kappa = covariance_condition_number(np.eye(5))
        self.assertAlmostEqual(kappa, 1.0, places=6)

    def test_diagonal_matrix_kappa(self):
        """Diagonal matrix kappa equals max/min eigenvalue ratio."""
        cov = np.diag([4.0, 2.0, 1.0])
        kappa = covariance_condition_number(cov)
        self.assertAlmostEqual(kappa, 4.0, places=6)

    def test_singular_matrix_returns_inf(self):
        """Singular matrix (zero eigenvalue) returns infinity."""
        cov = np.array([[1.0, 0.0], [0.0, 0.0]])
        kappa = covariance_condition_number(cov)
        self.assertEqual(kappa, float("inf"))

    def test_invalid_shape_returns_inf(self):
        """Non-square matrix returns infinity."""
        kappa = covariance_condition_number(np.array([[1.0, 2.0, 3.0]]))
        self.assertEqual(kappa, float("inf"))

    def test_empty_matrix_returns_inf(self):
        """Empty matrix returns infinity."""
        kappa = covariance_condition_number(np.zeros((0, 0)))
        self.assertEqual(kappa, float("inf"))


class TestConvergenceDetectorReset(unittest.TestCase):
    """Reset clears internal state for a new run."""

    def test_reset_clears_history_and_streak(self):
        """After reset, detector behaves as freshly constructed."""
        detector = ConvergenceDetector(patience=2, min_generations=0)
        for gen in range(10):
            detector.update(gen, 1.0)
        self.assertGreater(detector.generations_recorded, 0)

        detector.reset()
        self.assertEqual(detector.generations_recorded, 0)
        self.assertEqual(detector.stagnant_streak, 0)


class TestConvergenceDetectorDefaults(unittest.TestCase):
    """Module-level constants match expected conservative defaults."""

    def test_module_defaults(self):
        """Module constants have the specified default values."""
        self.assertAlmostEqual(CONVERGENCE_FITNESS_TOLERANCE, 1e-4)
        self.assertEqual(CONVERGENCE_PATIENCE, 5)
        self.assertAlmostEqual(CONVERGENCE_MAX_CONDITION_NUMBER, 1e6)
        self.assertEqual(CONVERGENCE_MIN_GENERATIONS, 10)

    def test_detector_uses_module_defaults(self):
        """Default-constructed detector uses module-level constants."""
        detector = ConvergenceDetector()
        self.assertAlmostEqual(detector.fitness_tolerance, CONVERGENCE_FITNESS_TOLERANCE)
        self.assertEqual(detector.patience, CONVERGENCE_PATIENCE)
        self.assertAlmostEqual(detector.max_condition_number, CONVERGENCE_MAX_CONDITION_NUMBER)
        self.assertEqual(detector.min_generations, CONVERGENCE_MIN_GENERATIONS)


if __name__ == "__main__":
    unittest.main()

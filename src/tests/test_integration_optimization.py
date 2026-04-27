"""End-to-end integration test for a tiny CMA-ES-like optimization loop.

Role in runtime architecture:
    Exercises candidate generation, fitness scoring, and population ranking in
    a minimal optimization loop to verify that the optimization pipeline
    connects correctly without a running UI.
Key collaborators:
    - ``robot_grasp.optimization.core.engine``
    - ``robot_grasp.optimization.core.fitness``
    - ``robot_grasp.optimization.core.evolution``
Invariants and safety constraints:
    - Fitness values must be finite for valid inputs.
    - Candidate clipping must keep values within defined search bounds.
"""

import unittest

import numpy as np
import pytest

from robot_grasp.optimization.core.fitness import compute_fitness_score
from robot_grasp.optimization.core.engine import random_candidate
from robot_grasp.optimization.core.evolution import clip_candidate
from robot_grasp.optimization.core import defaults as opt_defaults


class TestHeadlessOptimizationStrictMode(unittest.TestCase):
    """Validate headless optimization rejects realism-reducing sensor fallbacks."""

    def test_headless_rejects_disabled_strict_sensor_mode_before_runtime_start(self):
        from robot_grasp.optimization.headless_runner import run_headless_optimization_batch

        for disabled_value in (False, "false"):
            with self.subTest(disabled_value=disabled_value):
                with self.assertRaises(ValueError):
                    run_headless_optimization_batch(
                        {"optimization_sensor_model_strict_mode": disabled_value},
                        ["pincer/two_finger/scene.xml"],
                        state_factory=lambda: self.fail("state factory should not be called"),
                        physics_factory=lambda _state: self.fail("physics factory should not be called"),
                        session_factory=lambda _state, _config: self.fail("session factory should not be called"),
                    )


@pytest.mark.integration
class TestMiniOptimizationLoop(unittest.TestCase):
    """Run a tiny CMA-ES-like loop: generate, score, rank, repeat."""

    def _make_search_config(self):
        """Build minimal search configuration for candidate generation."""
        return {
            "sensor_groups": [["tactile_left_tip"]],
            "families": ["N1"],
            "scenarios": ["default"],
            "young_range": (opt_defaults.OPT_YOUNG_MIN, opt_defaults.OPT_YOUNG_MAX),
            "damping_range": (opt_defaults.OPT_DAMPING_MIN, opt_defaults.OPT_DAMPING_MAX),
            "poisson_range": (opt_defaults.OPT_POISSON_MIN, opt_defaults.OPT_POISSON_MAX),
            "material_cfg": {"mode": "continuous", "enabled": True},
            "controller_cfg": {"enabled": False, "fixed_manual": {}},
        }

    @staticmethod
    def _synthetic_fitness(candidate):
        """Compute fitness using synthetic error/effort data."""
        rng = np.random.default_rng(abs(hash(str(candidate))) % (2**31))
        n_samples = 20
        force_errors = rng.uniform(0.0, 2.0, size=n_samples).tolist()
        ideal_gaps = rng.uniform(0.0, 1.0, size=n_samples).tolist()
        overshoots = rng.uniform(0.0, 0.5, size=n_samples).tolist()
        efforts = rng.uniform(0.0, 0.3, size=n_samples).tolist()
        compute_ms = rng.uniform(0.0, 5.0, size=n_samples).tolist()

        weights = {
            "error": 1.0,
            "ideal_input": 0.35,
            "overshoot": 0.60,
            "stability": 0.20,
            "command_effort": 0.05,
            "controller_compute": 0.0,
            "noise_quality": 0.15,
        }

        fitness, _ = compute_fitness_score(
            force_errors=force_errors,
            ideal_input_gaps=ideal_gaps,
            overshoots=overshoots,
            command_efforts=efforts,
            controller_compute_ms_values=compute_ms,
            weights=weights,
        )
        return fitness

    def test_tiny_evolution_produces_finite_fitness(self):
        """Two generations with pop_size=2 must yield finite best fitness."""
        cfg = self._make_search_config()
        rng = np.random.default_rng(42)

        n_generations = 2
        pop_size = 2
        best_fitness = -np.inf

        for _gen in range(n_generations):
            population = [
                random_candidate(rng, **cfg)
                for _ in range(pop_size)
            ]

            scored = []
            for candidate in population:
                fitness = self._synthetic_fitness(candidate)
                self.assertTrue(
                    np.isfinite(fitness),
                    f"Non-finite fitness: {fitness}",
                )
                scored.append((fitness, candidate))

            scored.sort(key=lambda x: x[0], reverse=True)
            best_fitness = max(best_fitness, scored[0][0])

        self.assertTrue(np.isfinite(best_fitness))
        self.assertGreater(best_fitness, -np.inf)

    def test_candidates_are_clipped_within_bounds(self):
        """Generated candidates must have material values within search bounds."""
        cfg = self._make_search_config()
        rng = np.random.default_rng(7)

        for _ in range(5):
            candidate = random_candidate(rng, **cfg)
            clipped = clip_candidate(candidate)

            young = float(clipped.get("young", 0.0))
            self.assertGreaterEqual(young, opt_defaults.OPT_YOUNG_MIN)
            self.assertLessEqual(young, opt_defaults.OPT_YOUNG_MAX)

            damping = float(clipped.get("damping", 0.0))
            self.assertGreaterEqual(damping, opt_defaults.OPT_DAMPING_MIN)
            self.assertLessEqual(damping, opt_defaults.OPT_DAMPING_MAX)

            poisson = float(clipped.get("poisson", 0.0))
            self.assertGreaterEqual(poisson, opt_defaults.OPT_POISSON_MIN)
            self.assertLessEqual(poisson, opt_defaults.OPT_POISSON_MAX)


if __name__ == "__main__":
    unittest.main()

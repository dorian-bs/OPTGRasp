"""Tests for scenario cross-validation during optimization.

Role in runtime architecture:
    Validates the ScenarioCrossValidator split logic, generalization gap
    computation, event-driven evaluation path enforcement, and single-
    scenario edge-case handling.
Key collaborators:
    - ``robot_grasp.optimization.core.cross_validation.ScenarioCrossValidator``
Invariants and safety constraints:
    - Tests encode deterministic contracts as explicit assertions.
    - No timing-dependent or nondeterministic assertions.
"""

import unittest

from robot_grasp.optimization.core.cross_validation import (
    DEFAULT_VALIDATION_RATIO,
    GENERALIZATION_GAP_WARNING_THRESHOLD,
    ScenarioCrossValidator,
    _EPSILON,
)


class TestValidationSplitDisjointFromTraining(unittest.TestCase):
    """Train and validation sets must be disjoint and cover the full pool."""

    def test_no_overlap_between_train_and_val(self):
        """Train and validation scenario sets share no common elements."""
        cv = ScenarioCrossValidator(val_ratio=0.2)
        pool = ["s1", "s2", "s3", "s4", "s5"]
        train, val = cv.split_scenarios(pool)

        self.assertEqual(len(set(train) & set(val)), 0,
                         "Train and validation sets must be disjoint")

    def test_union_covers_full_pool(self):
        """Union of train and validation equals the original pool (order-independent)."""
        cv = ScenarioCrossValidator(val_ratio=0.2)
        pool = ["s1", "s2", "s3", "s4", "s5"]
        train, val = cv.split_scenarios(pool)

        self.assertEqual(set(train) | set(val), set(pool))

    def test_split_respects_approximate_ratio(self):
        """Validation set size is approximately val_ratio * pool_size."""
        cv = ScenarioCrossValidator(val_ratio=0.2)
        pool = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
        train, val = cv.split_scenarios(pool)

        # 20% of 10 = 2
        self.assertEqual(len(val), 2)
        self.assertEqual(len(train), 8)

    def test_split_deduplicates_input(self):
        """Duplicate scenario IDs are removed before splitting."""
        cv = ScenarioCrossValidator(val_ratio=0.2)
        pool = ["s1", "s2", "s1", "s3", "s2", "s4", "s5"]
        train, val = cv.split_scenarios(pool)

        all_ids = train + val
        self.assertEqual(len(all_ids), len(set(all_ids)),
                         "Duplicates must be removed")
        self.assertEqual(set(all_ids), {"s1", "s2", "s3", "s4", "s5"})

    def test_split_with_two_scenarios(self):
        """With exactly two scenarios, one goes to train and one to validation."""
        cv = ScenarioCrossValidator(val_ratio=0.5)
        train, val = cv.split_scenarios(["alpha", "beta"])

        self.assertEqual(len(train), 1)
        self.assertEqual(len(val), 1)
        self.assertNotEqual(train[0], val[0])

    def test_val_count_at_least_one_when_ratio_nonzero(self):
        """Even with a small pool and small ratio, validation gets at least one scenario."""
        cv = ScenarioCrossValidator(val_ratio=0.1)
        train, val = cv.split_scenarios(["x", "y", "z"])

        self.assertGreaterEqual(len(val), 1)
        self.assertGreater(len(train), 0)

    def test_properties_reflect_last_split(self):
        """After split, train_scenarios and val_scenarios properties are set."""
        cv = ScenarioCrossValidator(val_ratio=0.4)
        pool = ["a", "b", "c", "d", "e"]
        cv.split_scenarios(pool)

        self.assertEqual(set(cv.train_scenarios) | set(cv.val_scenarios), set(pool))
        self.assertTrue(cv.validation_active)


class TestGeneralizationGapComputedCorrectly(unittest.TestCase):
    """Generalization gap math must match the specification formula."""

    def test_identical_fitness_gives_zero_gap(self):
        """When train and val fitness are equal, gap is zero."""
        gap = ScenarioCrossValidator.compute_gap(-0.5, -0.5)
        self.assertAlmostEqual(gap, 0.0, places=10)

    def test_known_gap_value(self):
        """gap = abs(train - val) / max(abs(train), epsilon)."""
        # train=-1.0, val=-0.8 => gap = abs(-1.0 - (-0.8)) / abs(-1.0) = 0.2/1.0 = 0.2
        gap = ScenarioCrossValidator.compute_gap(-1.0, -0.8)
        self.assertAlmostEqual(gap, 0.2, places=10)

    def test_gap_with_zero_train_fitness(self):
        """When train fitness is zero, denominator uses epsilon."""
        gap = ScenarioCrossValidator.compute_gap(0.0, -0.5)
        expected = abs(0.0 - (-0.5)) / max(abs(0.0), _EPSILON)
        self.assertAlmostEqual(gap, expected, places=6)

    def test_gap_is_always_non_negative(self):
        """Gap is always >= 0 regardless of sign of fitness values."""
        test_cases = [
            (-2.0, -1.0),
            (-1.0, -2.0),
            (0.5, -0.5),
            (-0.5, 0.5),
            (0.0, 0.0),
        ]
        for train_f, val_f in test_cases:
            gap = ScenarioCrossValidator.compute_gap(train_f, val_f)
            self.assertGreaterEqual(gap, 0.0,
                                    f"Gap must be non-negative for ({train_f}, {val_f})")

    def test_record_generation_computes_and_stores_gap(self):
        """record_generation stores gap and returns it."""
        cv = ScenarioCrossValidator()
        gap = cv.record_generation(0, train_fitness=-1.0, val_fitness=-0.8)

        self.assertIsNotNone(gap)
        self.assertAlmostEqual(gap, 0.2, places=10)
        self.assertEqual(len(cv.generalization_gap_history), 1)
        self.assertEqual(len(cv.validation_fitness_history), 1)
        self.assertAlmostEqual(cv.validation_fitness_history[0], -0.8)

    def test_record_generation_returns_none_when_no_validation(self):
        """When val_fitness is None, no gap is recorded."""
        cv = ScenarioCrossValidator()
        gap = cv.record_generation(0, train_fitness=-1.0, val_fitness=None)

        self.assertIsNone(gap)
        self.assertEqual(len(cv.generalization_gap_history), 0)


class TestValidationUsesEventDrivenPath(unittest.TestCase):
    """Validation evaluation must always use the event-driven path."""

    def test_uses_event_driven_property_is_true(self):
        """The uses_event_driven_path property reports True."""
        cv = ScenarioCrossValidator()
        self.assertTrue(cv.uses_event_driven_path,
                        "Validation must always use event-driven evaluation path")

    def test_evaluate_validation_calls_evaluate_fn(self):
        """evaluate_validation delegates to the provided evaluate_fn."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["s1", "s2", "s3", "s4", "s5"])

        call_log = []

        def mock_evaluate_fn(candidate, scenario_pool):
            call_log.append({
                "candidate": dict(candidate),
                "scenario_pool": list(scenario_pool),
            })
            return -0.5, {"mock": True}

        candidate = {"param": 1.0}
        result = cv.evaluate_validation(
            candidate,
            evaluate_fn=mock_evaluate_fn,
        )

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result, -0.5)
        self.assertEqual(len(call_log), 1)
        self.assertEqual(call_log[0]["scenario_pool"], cv.val_scenarios)

    def test_evaluate_validation_returns_none_without_evaluate_fn(self):
        """Without evaluate_fn, evaluate_validation returns None (dry-run)."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["s1", "s2", "s3"])

        result = cv.evaluate_validation({"param": 1.0})
        self.assertIsNone(result)

    def test_evaluate_validation_returns_none_when_no_val_scenarios(self):
        """When validation set is empty, evaluate_validation returns None."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["single_scenario"])

        called = []

        def mock_fn(c, p):
            called.append(True)
            return -1.0, {}

        result = cv.evaluate_validation({"param": 1.0}, evaluate_fn=mock_fn)
        self.assertIsNone(result)
        self.assertEqual(len(called), 0,
                         "evaluate_fn must not be called when no val scenarios")


class TestSingleScenarioSkipsValidation(unittest.TestCase):
    """When only one scenario is available, validation is entirely skipped."""

    def test_single_scenario_produces_empty_validation_set(self):
        """One scenario means validation set is empty."""
        cv = ScenarioCrossValidator(val_ratio=0.2)
        train, val = cv.split_scenarios(["only_one"])

        self.assertEqual(train, ["only_one"])
        self.assertEqual(val, [])

    def test_single_scenario_validation_not_active(self):
        """validation_active is False with one scenario."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["only_one"])

        self.assertFalse(cv.validation_active)

    def test_empty_pool_produces_empty_sets(self):
        """Empty scenario pool results in empty train and validation."""
        cv = ScenarioCrossValidator()
        train, val = cv.split_scenarios([])

        self.assertEqual(train, [])
        self.assertEqual(val, [])
        self.assertFalse(cv.validation_active)


class TestScenarioCrossValidatorDefaults(unittest.TestCase):
    """Module-level constants match expected defaults."""

    def test_default_val_ratio(self):
        """Default validation ratio is 0.2."""
        self.assertAlmostEqual(DEFAULT_VALIDATION_RATIO, 0.2)

    def test_default_gap_warning_threshold(self):
        """Default gap warning threshold is 0.2."""
        self.assertAlmostEqual(GENERALIZATION_GAP_WARNING_THRESHOLD, 0.2)

    def test_default_constructed_validator_uses_defaults(self):
        """Default-constructed validator uses module-level constants."""
        cv = ScenarioCrossValidator()
        self.assertAlmostEqual(cv.val_ratio, DEFAULT_VALIDATION_RATIO)
        self.assertAlmostEqual(cv.gap_warning_threshold, GENERALIZATION_GAP_WARNING_THRESHOLD)


class TestScenarioCrossValidatorSummary(unittest.TestCase):
    """Summary output contains expected fields."""

    def test_summary_without_validation(self):
        """Summary when no validation was performed."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["only_one"])
        summary = cv.summary()

        self.assertFalse(summary["validation_active"])
        self.assertEqual(summary["val_scenario_count"], 0)
        self.assertEqual(summary["train_scenario_count"], 1)

    def test_summary_with_validation_history(self):
        """Summary includes fitness and gap history after generations."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["s1", "s2", "s3", "s4", "s5"])
        cv.record_generation(0, train_fitness=-1.0, val_fitness=-0.8)
        cv.record_generation(1, train_fitness=-0.9, val_fitness=-0.85)

        summary = cv.summary()

        self.assertTrue(summary["validation_active"])
        self.assertEqual(len(summary["validation_fitness_history"]), 2)
        self.assertEqual(len(summary["generalization_gap_history"]), 2)
        self.assertIn("final_validation_fitness", summary)
        self.assertIn("final_generalization_gap", summary)
        self.assertIn("mean_generalization_gap", summary)


class TestScenarioCrossValidatorReset(unittest.TestCase):
    """Reset clears all internal state."""

    def test_reset_clears_state(self):
        """After reset, validator is in initial state."""
        cv = ScenarioCrossValidator()
        cv.split_scenarios(["s1", "s2", "s3", "s4", "s5"])
        cv.record_generation(0, train_fitness=-1.0, val_fitness=-0.8)

        cv.reset()

        self.assertEqual(cv.train_scenarios, [])
        self.assertEqual(cv.val_scenarios, [])
        self.assertEqual(cv.validation_fitness_history, [])
        self.assertEqual(cv.generalization_gap_history, [])
        self.assertFalse(cv.validation_active)


if __name__ == "__main__":
    unittest.main()

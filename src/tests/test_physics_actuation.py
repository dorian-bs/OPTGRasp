"""Unit tests for physics actuation helper functions.

Role in runtime architecture:
    Verifies deterministic behavior of ``normalize_pair`` and
    ``distribute_side_command`` from the actuation mixin module.
Key collaborators:
    - ``robot_grasp.ui.runtime.physics.mixins.actuation``
Invariants and safety constraints:
    - Actuation distribution must be deterministic and weight-preserving.
    - normalize_pair must return 0.5/0.5 for zero inputs (safe fallback).
"""

import math
import unittest

from robot_grasp.ui.runtime.physics.mixins.actuation import (
    distribute_side_command,
    normalize_pair,
)


class TestNormalizePair(unittest.TestCase):
    """Validate normalize_pair produces correctly scaled output pairs."""

    def test_both_zero_returns_equal_halves(self):
        """Validate zero inputs produce a safe 0.5/0.5 fallback."""
        a, b = normalize_pair(0.0, 0.0)
        self.assertAlmostEqual(a, 0.5)
        self.assertAlmostEqual(b, 0.5)

    def test_tiny_values_below_epsilon_return_equal_halves(self):
        """Validate sub-epsilon inputs are treated as zero."""
        a, b = normalize_pair(1e-12, 1e-12)
        self.assertAlmostEqual(a, 0.5)
        self.assertAlmostEqual(b, 0.5)

    def test_positive_values_normalize_to_unit_sum(self):
        """Validate positive inputs normalize so a/s + b/s == 1."""
        a, b = normalize_pair(3.0, 7.0)
        self.assertAlmostEqual(a, 0.3)
        self.assertAlmostEqual(b, 0.7)
        self.assertAlmostEqual(a + b, 1.0)

    def test_negative_values_preserve_sign(self):
        """Validate negative values preserve their sign through normalization."""
        a, b = normalize_pair(-2.0, 8.0)
        self.assertAlmostEqual(a + b, 0.6)
        self.assertLess(a, 0.0)
        self.assertGreater(b, 0.0)

    def test_equal_values_return_equal_halves(self):
        """Validate equal positive values produce 0.5/0.5."""
        a, b = normalize_pair(5.0, 5.0)
        self.assertAlmostEqual(a, 0.5)
        self.assertAlmostEqual(b, 0.5)

    def test_one_zero_other_positive(self):
        """Validate one zero and one positive returns 0.0 and 1.0."""
        a, b = normalize_pair(0.0, 4.0)
        self.assertAlmostEqual(a, 0.0)
        self.assertAlmostEqual(b, 1.0)

    def test_both_negative_preserves_signs(self):
        """Validate both-negative inputs stay negative after normalization."""
        a, b = normalize_pair(-3.0, -7.0)
        self.assertAlmostEqual(a, -0.3)
        self.assertAlmostEqual(b, -0.7)


class TestDistributeSideCommand(unittest.TestCase):
    """Validate distribute_side_command allocates command across actuators."""

    def test_empty_indices_returns_empty_dict(self):
        """Validate empty actuator list produces no offsets."""
        offsets = distribute_side_command(1.0, [], [])
        self.assertEqual(offsets, {})

    def test_single_actuator_unit_direction(self):
        """Validate single actuator gets full command scaled by direction."""
        offsets = distribute_side_command(2.0, [0], [1.0])
        self.assertEqual(len(offsets), 1)
        self.assertAlmostEqual(offsets[0], 2.0)

    def test_single_actuator_negative_direction(self):
        """Validate negative direction inverts the command."""
        offsets = distribute_side_command(2.0, [3], [-1.0])
        self.assertAlmostEqual(offsets[3], -2.0)

    def test_multiple_actuators_uniform_weight(self):
        """Validate uniform weights distribute equally across actuators."""
        offsets = distribute_side_command(1.0, [0, 1, 2], [1.0, 1.0, 1.0])
        self.assertEqual(len(offsets), 3)
        for idx in [0, 1, 2]:
            self.assertAlmostEqual(offsets[idx], 1.0)

    def test_prox_dist_weights_distribute_correctly(self):
        """Validate proximal/distal weights split command as expected."""
        offsets = distribute_side_command(
            10.0, [0, 1], [1.0, 1.0], prox_w=0.7, dist_w=0.3,
        )
        self.assertAlmostEqual(offsets[0], 10.0 * 1.0 * 0.7)
        self.assertAlmostEqual(offsets[1], 10.0 * 1.0 * 0.3)

    def test_three_actuators_with_prox_dist_weights(self):
        """Validate 3-actuator split: prox gets prox_w, others share dist_w."""
        offsets = distribute_side_command(
            6.0, [0, 1, 2], [1.0, -1.0, 1.0], prox_w=0.6, dist_w=0.4,
        )
        self.assertEqual(len(offsets), 3)
        # First actuator gets prox weight
        self.assertAlmostEqual(offsets[0], 6.0 * 1.0 * 0.6)
        # Remaining two share dist_w equally
        per_tail = 0.4 / 2.0
        self.assertAlmostEqual(offsets[1], 6.0 * (-1.0) * per_tail)
        self.assertAlmostEqual(offsets[2], 6.0 * 1.0 * per_tail)

    def test_zero_command_produces_zero_offsets(self):
        """Validate zero command zeroes all offsets regardless of weights."""
        offsets = distribute_side_command(
            0.0, [0, 1], [1.0, -1.0], prox_w=0.5, dist_w=0.5,
        )
        for v in offsets.values():
            self.assertAlmostEqual(v, 0.0)

    def test_direction_shorter_than_indices_pads_last(self):
        """Validate direction list shorter than indices pads with last value."""
        offsets = distribute_side_command(1.0, [0, 1, 2], [-1.0])
        self.assertEqual(len(offsets), 3)
        # All should use direction -1.0
        for idx in [0, 1, 2]:
            self.assertAlmostEqual(offsets[idx], -1.0)

    def test_scalar_direction_broadcasts_to_all(self):
        """Validate scalar direction value broadcasts to all actuators."""
        offsets = distribute_side_command(2.0, [5, 6], -1.0)
        self.assertAlmostEqual(offsets[5], -2.0)
        self.assertAlmostEqual(offsets[6], -2.0)

    def test_integer_indices_are_preserved(self):
        """Validate returned dict keys are Python int."""
        offsets = distribute_side_command(1.0, [3, 7], [1.0, 1.0])
        for key in offsets:
            self.assertIsInstance(key, int)


if __name__ == "__main__":
    unittest.main()

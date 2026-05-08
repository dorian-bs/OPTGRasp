"""Regression and contract coverage for tests.test_ui_previous_run_time_alignment.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.interaction.runtime.UIRuntimeMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

from robot_grasp.ui.dashboard.interaction.runtime import UIRuntimeMixin


class TestUIPreviousRunTimeAlignment(unittest.TestCase):
    """Validate time-axis rebasing for previous-run overlay alignment."""
    def test_overlay_time_axis_rebases_when_not_full_history(self):
        """Validate overlay time axis rebases when not full history."""
        raw = [12.5, 12.7, 13.0]

        aligned = UIRuntimeMixin._overlay_time_axis(raw, full_history=False)

        self.assertAlmostEqual(aligned[0], 0.0, places=9)
        self.assertAlmostEqual(aligned[1], 0.2, places=9)
        self.assertAlmostEqual(aligned[2], 0.5, places=9)

    def test_overlay_time_axis_keeps_absolute_when_full_history(self):
        """Validate overlay time axis keeps absolute when full history."""
        raw = [12.5, 12.7, 13.0]

        aligned = UIRuntimeMixin._overlay_time_axis(raw, full_history=True)

        self.assertEqual(aligned, raw)


if __name__ == "__main__":
    unittest.main()

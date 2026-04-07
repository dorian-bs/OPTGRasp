"""Regression and contract coverage for tests.test_optimization_family_selector.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin


class _DummyOptimization(UIOptimizationMixin):
    def __init__(self):
        self.optimization_sensor_families_text = ""
        self.save_calls = 0

    def _save_optimization_preferences(self):
        self.save_calls += 1

    @staticmethod
    def _sensor_family_items():
        return ["ideal", "N1", "A2"]


class TestOptimizationFamilySelector(unittest.TestCase):
    """Validate sensor family checkbox ordering and subset text persistence."""
    def test_sensor_family_checkbox_updates_subset_text_in_preferred_order(self):
        """Validate sensor family checkbox updates subset text in preferred order."""
        ui = _DummyOptimization()

        ui._set_optimization_selector_checkbox(
            sender=None,
            app_data=True,
            user_data={"kind": "sensor_family", "value": "A2"},
        )
        ui._set_optimization_selector_checkbox(
            sender=None,
            app_data=True,
            user_data={"kind": "sensor_family", "value": "ideal"},
        )

        self.assertEqual(ui.optimization_sensor_families_text, "ideal, A2")
        self.assertEqual(ui.save_calls, 2)

    def test_sensor_family_checkbox_does_not_implicitly_add_ideal(self):
        """Validate sensor family checkbox does not implicitly add ideal."""
        ui = _DummyOptimization()

        ui._set_optimization_selector_checkbox(
            sender=None,
            app_data=True,
            user_data={"kind": "sensor_family", "value": "A2"},
        )

        self.assertEqual(ui.optimization_sensor_families_text, "A2")

    def test_sensor_family_checkbox_remove_updates_text(self):
        """Validate sensor family checkbox remove updates text."""
        ui = _DummyOptimization()
        ui.optimization_sensor_families_text = "ideal, N1, A2"

        ui._set_optimization_selector_checkbox(
            sender=None,
            app_data=False,
            user_data={"kind": "sensor_family", "value": "N1"},
        )

        self.assertEqual(ui.optimization_sensor_families_text, "ideal, A2")

    def test_selected_sensor_families_defaults_to_non_ideal_when_empty(self):
        """Validate selected sensor families defaults to non ideal when empty."""
        ui = _DummyOptimization()

        selected = ui._selected_sensor_families("")

        self.assertEqual(selected, ["A2", "N1"])


if __name__ == "__main__":
    unittest.main()

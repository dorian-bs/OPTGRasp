"""Regression and contract coverage for tests.test_scenario_registry.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.config.scenarios.catalog.SCENARIO_REGISTRY`
    - `robot_grasp.config.scenarios.catalog.get_scenario`
    - `robot_grasp.config.scenarios.catalog.list_scenario_ids`
    - `robot_grasp.config.scenarios.catalog.list_scenario_labels`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


import unittest

import numpy as np

from robot_grasp.config.scenarios.catalog import (
    SCENARIO_REGISTRY,
    get_scenario,
    list_scenario_ids,
    list_scenario_labels,
    resolve_scenario_id,
    scenario_id_to_label,
    scenario_label_to_id,
)
from robot_grasp.config.scenarios.models import RobotBinding, ScenarioDefinition
from robot_grasp.config.scenarios.runtime import ScenarioPlayer


class TestScenarioRegistryLookup(unittest.TestCase):
    """Registry queries return valid data."""

    def test_list_scenario_ids_non_empty(self):
        """Validate list scenario ids non empty."""
        ids = list_scenario_ids()
        self.assertGreater(len(ids), 0)
        self.assertIn("manual_hold", ids)

    def test_list_scenario_labels_matches_ids(self):
        """Validate list scenario labels matches ids."""
        ids = list_scenario_ids()
        labels = list_scenario_labels()
        self.assertEqual(len(ids), len(labels))

    def test_get_scenario_returns_definition(self):
        """Validate get scenario returns definition."""
        scenario = get_scenario("manual_hold")
        self.assertIsInstance(scenario, ScenarioDefinition)
        self.assertEqual(scenario.scenario_id, "manual_hold")

    def test_get_all_registered_scenarios_have_required_fields(self):
        """Validate get all registered scenarios have required fields."""
        for sid in list_scenario_ids():
            s = get_scenario(sid)
            self.assertIsNotNone(s.times)
            self.assertIsNotNone(s.values)
            self.assertIsNotNone(s.channels)
            self.assertEqual(len(s.times), s.values.shape[0])
            self.assertEqual(len(s.channels), s.values.shape[1])


class TestScenarioIdResolution(unittest.TestCase):
    """Alias resolution and fallback behavior."""

    def test_direct_id(self):
        """Validate direct id."""
        self.assertEqual(resolve_scenario_id("lift_cycle"), "lift_cycle")
        self.assertEqual(resolve_scenario_id("squeeze_hold"), "squeeze_hold")

    def test_legacy_alias(self):
        """Validate legacy alias."""
        self.assertEqual(resolve_scenario_id("bench_lift"), "lift_cycle")
        self.assertEqual(resolve_scenario_id("squeezing"), "squeeze_hold")

    def test_unknown_id_falls_back_to_manual_hold(self):
        """Validate unknown id falls back to manual hold."""
        self.assertEqual(resolve_scenario_id("nonexistent_scenario"), "manual_hold")

    def test_empty_string_falls_back(self):
        """Validate empty string falls back."""
        self.assertEqual(resolve_scenario_id(""), "manual_hold")

    def test_none_falls_back(self):
        """Validate none falls back."""
        self.assertEqual(resolve_scenario_id(None), "manual_hold")


class TestScenarioLabelMapping(unittest.TestCase):
    """Label <-> id conversion."""

    def test_id_to_label(self):
        """Validate id to label."""
        label = scenario_id_to_label("lift_cycle")
        self.assertEqual(label, "Lift Cycle")

    def test_label_to_id(self):
        """Validate label to id."""
        sid = scenario_label_to_id("Lift Cycle")
        self.assertEqual(sid, "lift_cycle")

    def test_unknown_label_falls_back(self):
        """Validate unknown label falls back."""
        sid = scenario_label_to_id("Nonexistent Label")
        self.assertEqual(sid, "manual_hold")

    def test_roundtrip(self):
        """Validate roundtrip."""
        for sid in list_scenario_ids():
            label = scenario_id_to_label(sid)
            back = scenario_label_to_id(label)
            self.assertEqual(back, sid)


class TestScenarioForceTargets(unittest.TestCase):
    """Scenarios with force targets have valid time-series data."""

    @staticmethod
    def _longest_exact_hold_duration(times, values, level):
        longest = 0.0
        for idx in range(len(values) - 1):
            if float(values[idx]) == float(level) and float(values[idx + 1]) == float(level):
                longest = max(longest, float(times[idx + 1]) - float(times[idx]))
        return float(longest)

    def test_lift_cycle_has_force_targets(self):
        """Validate lift cycle has force targets."""
        s = get_scenario("lift_cycle")
        self.assertIsNotNone(s.target_force_times)
        self.assertIsNotNone(s.target_force_values)
        self.assertEqual(len(s.target_force_times), len(s.target_force_values))

    def test_manual_hold_has_no_force_targets(self):
        """Validate manual hold has no force targets."""
        s = get_scenario("manual_hold")
        self.assertIsNone(s.target_force_times)
        self.assertIsNone(s.target_force_values)

    def test_interaction_stress_long_has_force_targets_and_releases(self):
        """Validate interaction stress long has force targets and releases."""
        s = get_scenario("interaction_stress_long")
        self.assertIsNotNone(s.target_force_times)
        self.assertIsNotNone(s.target_force_values)
        self.assertEqual(len(s.target_force_times), len(s.target_force_values))
        self.assertGreater(float(np.max(s.target_force_values)), 0.8)
        self.assertLessEqual(float(np.min(s.target_force_values)), 0.08)

    def test_interaction_stress_long_has_long_horizon(self):
        """Validate interaction stress long has long horizon."""
        s = get_scenario("interaction_stress_long")
        self.assertGreaterEqual(float(s.times[-1]), 12.0)

    def test_interaction_stress_long_has_stabilization_plateaus(self):
        """Validate interaction stress long has stabilization plateaus."""
        s = get_scenario("interaction_stress_long")
        self.assertIsNotNone(s.target_force_times)
        self.assertIsNotNone(s.target_force_values)

        t = np.asarray(s.target_force_times, dtype=float)
        v = np.asarray(s.target_force_values, dtype=float)
        peak = float(np.max(v))

        max_hold = self._longest_exact_hold_duration(t, v, peak)
        near_02_hold = self._longest_exact_hold_duration(t, v, 0.2)

        self.assertGreaterEqual(max_hold, 2.0)
        self.assertGreaterEqual(near_02_hold, 2.0)


class TestScenarioPlayer(unittest.TestCase):
    """Scenario player interpolation logic."""

    def _make_simple_scenario(self):
        """Build a minimal 2-channel scenario for testing."""
        return ScenarioDefinition(
            scenario_id="test",
            label="Test",
            channels=("ch_a", "ch_b"),
            times=np.array([0.0, 1.0, 2.0]),
            values=np.array([
                [0.0, 0.0],
                [1.0, -1.0],
                [0.0, 0.0],
            ]),
        )

    def test_sample_returns_correct_length(self):
        """Validate sample returns correct length."""
        player = ScenarioPlayer()
        player.scenario = self._make_simple_scenario()
        player.binding = RobotBinding(binding_id="test", channel_to_index={"ch_a": 0, "ch_b": 1})
        player.nu = 3
        action = player.sample(0.5)
        self.assertEqual(len(action), 3)

    def test_sample_interpolates_midpoint(self):
        """Validate sample interpolates midpoint."""
        player = ScenarioPlayer()
        player.scenario = self._make_simple_scenario()
        player.binding = RobotBinding(binding_id="test", channel_to_index={"ch_a": 0, "ch_b": 1})
        player.nu = 2
        action = player.sample(0.5)
        # At t=0.5: ch_a linearly from 0→1 is 0.5, ch_b from 0→-1 is -0.5
        self.assertAlmostEqual(action[0], 0.5, places=4)
        self.assertAlmostEqual(action[1], -0.5, places=4)

    def test_sample_at_exact_keyframe(self):
        """Validate sample at exact keyframe."""
        player = ScenarioPlayer()
        player.scenario = self._make_simple_scenario()
        player.binding = RobotBinding(binding_id="test", channel_to_index={"ch_a": 0, "ch_b": 1})
        player.nu = 2
        action = player.sample(1.0)
        self.assertAlmostEqual(action[0], 1.0, places=4)
        self.assertAlmostEqual(action[1], -1.0, places=4)

    def test_sample_with_no_binding_returns_zeros(self):
        """Validate sample with no binding returns zeros."""
        player = ScenarioPlayer()
        player.binding = None
        player.nu = 3
        action = player.sample(0.5)
        np.testing.assert_array_equal(action, np.zeros(3))

    def test_sample_unmapped_channels_ignored(self):
        """Validate sample unmapped channels ignored."""
        player = ScenarioPlayer()
        player.scenario = self._make_simple_scenario()
        # Only map ch_a, not ch_b
        player.binding = RobotBinding(binding_id="test", channel_to_index={"ch_a": 0})
        player.nu = 2
        action = player.sample(1.0)
        self.assertAlmostEqual(action[0], 1.0, places=4)
        self.assertAlmostEqual(action[1], 0.0, places=4)


if __name__ == "__main__":
    unittest.main()

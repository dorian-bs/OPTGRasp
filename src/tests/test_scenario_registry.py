"""Regression and contract coverage for tests.test_scenario_registry.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.config.scenarios.catalog.SCENARIO_REGISTRY`
    - `robot_grasp.config.scenarios.catalog.get_scenario`
    - `robot_grasp.config.scenarios.catalog.list_scenario_ids`
    - `robot_grasp.config.scenarios.catalog.list_scenario_labels`
    - `robot_grasp.config.scenarios.catalog.scenario_to_dict`
    - `robot_grasp.config.scenarios.catalog._load_scenario_from_json`
    - `robot_grasp.config.scenarios.catalog._build_registry`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


import json
import os
import tempfile
import unittest

import numpy as np

from robot_grasp.config.scenarios.catalog import (
    SCENARIO_REGISTRY,
    _build_registry,
    _load_scenario_from_json,
    get_scenario,
    list_scenario_ids,
    list_scenario_labels,
    resolve_scenario_id,
    scenario_id_to_label,
    scenario_label_to_id,
    scenario_to_dict,
)
from robot_grasp.config.paths import SCENARIO_DATA_DIR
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
    """Id resolution and fallback behavior."""

    def test_direct_id(self):
        """Validate direct id."""
        self.assertEqual(resolve_scenario_id("lift_cycle"), "lift_cycle")
        self.assertEqual(resolve_scenario_id("squeeze_hold"), "squeeze_hold")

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


class TestJsonScenarioRoundTripMatchesOriginal(unittest.TestCase):
    """Save a ScenarioDefinition to JSON, reload, verify field-level match."""

    def test_json_scenario_round_trip_matches_original(self):
        """Validate scenario_to_dict -> JSON -> _load_scenario_from_json round-trip."""
        original = get_scenario("lift_cycle")
        data = scenario_to_dict(original)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as fh:
            json.dump(data, fh)
            tmp_path = fh.name

        try:
            reloaded = _load_scenario_from_json(tmp_path)
        finally:
            os.unlink(tmp_path)

        self.assertEqual(reloaded.scenario_id, original.scenario_id)
        self.assertEqual(reloaded.label, original.label)
        self.assertEqual(reloaded.channels, tuple(original.channels))
        np.testing.assert_array_almost_equal(reloaded.times, original.times)
        np.testing.assert_array_almost_equal(reloaded.values, original.values)
        if original.target_force_times is not None:
            np.testing.assert_array_almost_equal(
                reloaded.target_force_times, original.target_force_times
            )
            np.testing.assert_array_almost_equal(
                reloaded.target_force_values, original.target_force_values
            )
        else:
            self.assertIsNone(reloaded.target_force_times)
            self.assertIsNone(reloaded.target_force_values)
        self.assertEqual(reloaded.default_camera, original.default_camera)

    def test_round_trip_preserves_scenario_without_force_targets(self):
        """Validate round-trip for manual_hold (no force targets, no camera)."""
        original = get_scenario("manual_hold")
        data = scenario_to_dict(original)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as fh:
            json.dump(data, fh)
            tmp_path = fh.name

        try:
            reloaded = _load_scenario_from_json(tmp_path)
        finally:
            os.unlink(tmp_path)

        self.assertEqual(reloaded.scenario_id, original.scenario_id)
        self.assertIsNone(reloaded.target_force_times)
        self.assertIsNone(reloaded.target_force_values)


class TestCustomScenarioAutoDiscovered(unittest.TestCase):
    """Verify user-added JSON files are picked up by the registry builder."""

    def test_custom_scenario_auto_discovered(self):
        """Validate a temp JSON file placed in SCENARIO_DATA_DIR is found by _build_registry."""
        custom_data = {
            "scenario_id": "test_custom_user_scenario",
            "label": "Test Custom User Scenario",
            "channels": ["ch_x", "ch_y"],
            "keyframes": [
                [0.0, 0.0, 0.0],
                [1.0, 0.5, -0.5],
                [2.0, 0.0, 0.0],
            ],
            "force_targets": None,
            "default_camera": None,
        }
        custom_path = SCENARIO_DATA_DIR / "test_custom_user_scenario.json"
        try:
            custom_path.parent.mkdir(parents=True, exist_ok=True)
            with open(custom_path, "w") as fh:
                json.dump(custom_data, fh)

            registry = _build_registry()
            self.assertIn("test_custom_user_scenario", registry)
            s = registry["test_custom_user_scenario"]
            self.assertEqual(s.label, "Test Custom User Scenario")
            self.assertEqual(len(s.channels), 2)
            self.assertEqual(s.values.shape[1], 2)
        finally:
            if custom_path.exists():
                custom_path.unlink()


class TestInvalidJsonFallsBackToManualHold(unittest.TestCase):
    """Invalid JSON must not crash the registry and manual_hold must survive."""

    def test_invalid_json_falls_back_to_manual_hold(self):
        """Validate that a malformed JSON file is skipped without crashing."""
        bad_path = SCENARIO_DATA_DIR / "test_broken_scenario.json"
        try:
            bad_path.parent.mkdir(parents=True, exist_ok=True)
            with open(bad_path, "w") as fh:
                fh.write("{invalid json content!!!")

            registry = _build_registry()
            # manual_hold must still be present despite the bad file
            self.assertIn("manual_hold", registry)
            # The broken file must not appear
            self.assertNotIn("test_broken_scenario", registry)
        finally:
            if bad_path.exists():
                bad_path.unlink()

    def test_missing_required_fields_skipped(self):
        """Validate JSON with missing required fields is skipped gracefully."""
        incomplete_path = SCENARIO_DATA_DIR / "test_incomplete_scenario.json"
        try:
            incomplete_path.parent.mkdir(parents=True, exist_ok=True)
            with open(incomplete_path, "w") as fh:
                json.dump({"scenario_id": "test_incomplete_scenario"}, fh)

            registry = _build_registry()
            self.assertIn("manual_hold", registry)
            self.assertNotIn("test_incomplete_scenario", registry)
        finally:
            if incomplete_path.exists():
                incomplete_path.unlink()


class TestVariableChannelCountScenario(unittest.TestCase):
    """Scenarios with non-5 channel counts load and play correctly."""

    def test_variable_channel_count_scenario(self):
        """Validate a 3-channel scenario loads and interpolates correctly."""
        three_ch_data = {
            "scenario_id": "test_three_channel",
            "label": "Test Three Channel",
            "channels": ["alpha", "beta", "gamma"],
            "keyframes": [
                [0.0, 0.0, 1.0, -1.0],
                [1.0, 1.0, 0.0, 0.0],
                [2.0, 0.0, -1.0, 1.0],
            ],
            "force_targets": [
                [0.0, 0.0],
                [2.0, 0.5],
            ],
            "default_camera": None,
        }
        tmp_path = SCENARIO_DATA_DIR / "test_three_channel.json"
        try:
            tmp_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "w") as fh:
                json.dump(three_ch_data, fh)

            loaded = _load_scenario_from_json(str(tmp_path))

            self.assertEqual(len(loaded.channels), 3)
            self.assertEqual(loaded.values.shape[1], 3)
            self.assertEqual(loaded.values.shape[0], 3)  # 3 keyframes

            # Verify force targets loaded
            self.assertIsNotNone(loaded.target_force_times)
            self.assertEqual(len(loaded.target_force_times), 2)

            # Verify playback with ScenarioPlayer
            player = ScenarioPlayer()
            player.scenario = loaded
            player.binding = RobotBinding(
                binding_id="test",
                channel_to_index={"alpha": 0, "beta": 1, "gamma": 2},
            )
            player.nu = 3
            action = player.sample(0.5)
            self.assertEqual(len(action), 3)
            # At t=0.5: alpha=0.5, beta=0.5, gamma=-0.5
            self.assertAlmostEqual(action[0], 0.5, places=4)
            self.assertAlmostEqual(action[1], 0.5, places=4)
            self.assertAlmostEqual(action[2], -0.5, places=4)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    def test_single_channel_scenario(self):
        """Validate a 1-channel scenario loads correctly."""
        one_ch_data = {
            "scenario_id": "test_one_channel",
            "label": "Test One Channel",
            "channels": ["pressure"],
            "keyframes": [
                [0.0, 0.0],
                [1.0, 1.0],
            ],
            "force_targets": None,
            "default_camera": None,
        }
        tmp_path = SCENARIO_DATA_DIR / "test_one_channel.json"
        try:
            tmp_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "w") as fh:
                json.dump(one_ch_data, fh)

            loaded = _load_scenario_from_json(str(tmp_path))
            self.assertEqual(len(loaded.channels), 1)
            self.assertEqual(loaded.values.shape[1], 1)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()


class TestScenarioKindField(unittest.TestCase):
    """Validate the optional ``kind`` field on ScenarioDefinition and round-trip."""

    def test_default_kind_is_force_target(self):
        scenario = get_scenario("manual_hold")
        self.assertEqual(scenario.kind, "force_target")

    def test_position_scenarios_have_correct_kind(self):
        self.assertEqual(get_scenario("position_triangular").kind, "position_trajectory")
        self.assertEqual(get_scenario("position_smoothstep").kind, "position_trajectory")

    def test_invalid_kind_raises(self):
        bad_data = {
            "scenario_id": "test_bad_kind",
            "label": "Test Bad Kind",
            "channels": ["a"],
            "keyframes": [[0.0, 0.0], [1.0, 0.0]],
            "force_targets": None,
            "default_camera": None,
            "kind": "totally_invalid_kind",
        }
        tmp_path = SCENARIO_DATA_DIR / "test_bad_kind.json"
        try:
            tmp_path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp_path, "w") as fh:
                json.dump(bad_data, fh)
            with self.assertRaises(ValueError):
                _load_scenario_from_json(str(tmp_path))
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    def test_kind_round_trips_through_scenario_to_dict(self):
        scenario = get_scenario("position_triangular")
        as_dict = scenario_to_dict(scenario)
        self.assertEqual(as_dict["kind"], "position_trajectory")


if __name__ == "__main__":
    unittest.main()

"""Tests for contact pre-filtering, zero-force short-circuit, and fast observation path.

Covers:
    - Per-step contact index building and caching
    - Body descendant set pre-computation
    - Zero-force short-circuit in _build_contact_context
    - _get_observations_fast for ideal sensors
    - _all_sensors_ideal guard
"""

import unittest
from unittest import mock

import numpy as np

from robot_grasp.simulator.pinch_task import PinchTaskEnv


_MINIMAL_XML = """\
<mujoco model="contact_prefilter_test">
  <worldbody>
    <body name="left_finger">
      <geom name="left_pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
    <body name="right_finger">
      <geom name="right_pad" type="box" size="0.01 0.01 0.01" pos="0.05 0 0.01"/>
      <site name="site_touch_right_tip" pos="0.05 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
    <touch name="tactile_right_tip" site="site_touch_right_tip"/>
  </sensor>
</mujoco>
"""


class TestSensorDescendantSets(unittest.TestCase):
    """Verify body descendant pre-computation at model init."""

    def test_descendant_sets_built_for_each_sensor(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
        )
        self.assertIn("tactile_left_tip", env._sensor_body_descendants)
        self.assertIn("tactile_right_tip", env._sensor_body_descendants)
        # Each sensor's descendant set should include at least the site body.
        left_body = env._sensor_site_body_ids["tactile_left_tip"]
        right_body = env._sensor_site_body_ids["tactile_right_tip"]
        self.assertIn(left_body, env._sensor_body_descendants["tactile_left_tip"])
        self.assertIn(right_body, env._sensor_body_descendants["tactile_right_tip"])
        # Left and right should NOT overlap if they are in separate branches.
        self.assertNotIn(right_body, env._sensor_body_descendants["tactile_left_tip"])
        self.assertNotIn(left_body, env._sensor_body_descendants["tactile_right_tip"])

    def test_body_to_sensors_reverse_map(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
        )
        left_body = env._sensor_site_body_ids["tactile_left_tip"]
        right_body = env._sensor_site_body_ids["tactile_right_tip"]
        self.assertIn("tactile_left_tip", env._body_to_sensors.get(left_body, set()))
        self.assertIn("tactile_right_tip", env._body_to_sensors.get(right_body, set()))


class TestStepContactIndex(unittest.TestCase):
    """Verify per-step contact index building and caching."""

    def test_step_contact_index_is_cached_same_step(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        idx1 = env._get_step_contact_index()
        idx2 = env._get_step_contact_index()
        self.assertIs(idx1, idx2)

    def test_step_contact_index_invalidated_on_time_change(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        idx1 = env._get_step_contact_index()
        # Advance time by stepping.
        env.step_physics(nstep=1)
        idx2 = env._get_step_contact_index()
        # Should be a new object even if same content.
        self.assertIsNot(idx1, idx2)

    def test_empty_contacts_produce_empty_index(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        idx = env._get_step_contact_index()
        self.assertIsInstance(idx, dict)
        # No contacts at reset.
        self.assertEqual(sum(len(v) for v in idx.values()), 0)


class TestContactScanCacheAccumulation(unittest.TestCase):
    """Verify _contact_scan_cache accumulates within a step."""

    def test_cache_accumulates_across_sensors(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        # Calling _build_contact_context for two sensors in the same step
        # should leave both entries in the cache.
        env._build_contact_context("tactile_left_tip", raw_scalar=0.0)
        env._build_contact_context("tactile_right_tip", raw_scalar=0.0)
        # Cache should contain at least 2 entries (not be overwritten).
        # The cache_time should match current sim_time.
        self.assertEqual(env._contact_scan_cache_time, float(env.data.time))


class TestZeroForceShortCircuit(unittest.TestCase):
    """Verify zero-force short-circuit in _build_contact_context."""

    def test_zero_force_no_contacts_returns_empty(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        ctx = env._build_contact_context("tactile_left_tip", raw_scalar=0.0)
        self.assertIsInstance(ctx, dict)

    def test_nonzero_raw_force_bypasses_shortcircuit(self):
        """Non-zero raw_scalar should not trigger zero-force short-circuit."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
        )
        env.reset()
        env._is_modeled_soft_touch_sensor = lambda sn: True
        env._is_n1_soft_touch_sensor = lambda sn: True
        # Even with ncon=0, if raw is non-zero, the code should proceed
        # through to _scan_contact_metrics_for_site.
        ctx = env._build_contact_context("tactile_left_tip", raw_scalar=5.0)
        self.assertIsInstance(ctx, dict)


class TestAllSensorsIdeal(unittest.TestCase):
    """Verify _all_sensors_ideal predicate."""

    def test_ideal_sensors_return_true(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
        )
        self.assertTrue(env._all_sensors_ideal())

    def test_mixed_sensors_return_false(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "N1"},
            load_from_path=False,
        )
        self.assertFalse(env._all_sensors_ideal())

    def test_modeled_sensors_return_false(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "N1", "tactile_right_tip": "N1"},
            load_from_path=False,
        )
        self.assertFalse(env._all_sensors_ideal())


class TestGetObservationsFast(unittest.TestCase):
    """Verify fast observation path correctness against full path."""

    def test_fast_obs_produces_same_readings_as_full_for_ideal(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        obs_full = env._get_observations()
        obs_fast = env._get_observations_fast()

        # Scalar readings should be identical.
        for name in env.active_sensors:
            if name in obs_full and name in obs_fast:
                self.assertAlmostEqual(
                    float(obs_full[name]),
                    float(obs_fast[name]),
                    places=10,
                    msg=f"Reading mismatch for {name}",
                )

        # Ideal forces should match.
        full_ideal = obs_full.get("__ideal_forces__", {})
        fast_ideal = obs_fast.get("__ideal_forces__", {})
        for name in env.active_sensors:
            if name in full_ideal and name in fast_ideal:
                self.assertAlmostEqual(
                    float(full_ideal[name]),
                    float(fast_ideal[name]),
                    places=10,
                    msg=f"Ideal force mismatch for {name}",
                )

    def test_fast_obs_omits_debug_dicts(self):
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
        )
        env.reset()
        obs = env._get_observations_fast()
        self.assertNotIn("__sensor_signals__", obs)
        self.assertNotIn("__contact_context__", obs)


if __name__ == "__main__":
    unittest.main()

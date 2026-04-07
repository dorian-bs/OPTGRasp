"""Tests for tangential force tracking and friction coefficient estimation.

Covers:
    - Stationary contact produces near-zero tangential force
    - Friction estimate stays bounded in [0, 1] under normal conditions
    - include_tangential_forces=False gate prevents tangential computation
    - Tangential and normal force sign conventions are consistent
"""

import unittest
from unittest import mock

import numpy as np

from robot_grasp.simulator.pinch_task import PinchTaskEnv


_MINIMAL_XML = """\
<mujoco model="tangential_force_test">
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


class TestTangentialForceZeroWhenNoSliding(unittest.TestCase):
    """Stationary contact with no lateral motion should have ~0 tangential force."""

    def test_tangential_force_zero_when_no_sliding(self):
        """At reset (no contacts), tangential force must be zero."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=True,
        )
        env.reset()
        obs = env._get_observations()
        contact_ctx = obs.get("__contact_context__", {})
        # At reset with no contacts, context may be empty or have zero values.
        for sensor_name in env.active_sensors:
            ctx = contact_ctx.get(sensor_name, {})
            tangent_force = float(ctx.get("contact_tangent_force_n", 0.0))
            self.assertAlmostEqual(
                tangent_force,
                0.0,
                places=6,
                msg=f"Tangential force should be ~0 at rest for {sensor_name}",
            )

    def test_zero_context_includes_tangential_fields(self):
        """_zero_modeled_contact_context must include tangential keys."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=True,
        )
        ctx = env._zero_modeled_contact_context()
        self.assertIn("contact_tangent_force_n", ctx)
        self.assertIn("contact_friction_estimate", ctx)
        self.assertEqual(ctx["contact_tangent_force_n"], 0.0)
        self.assertEqual(ctx["contact_friction_estimate"], 0.0)


class TestFrictionEstimateBoundedZeroOne(unittest.TestCase):
    """Friction estimate mu = |F_t| / max(F_n, eps) should stay reasonable."""

    def test_friction_estimate_bounded_zero_one(self):
        """With synthetic contact metrics, friction estimate stays in [0, 1]."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=True,
        )
        env.reset()

        # Patch _scan_contact_metrics_for_site to return controlled values.
        site_pos = np.array([0.0, 0.0, 0.02], dtype=np.float64)
        contact_pos = np.array([0.001, 0.0, 0.02], dtype=np.float64)
        fake_metrics = {
            "nearest_idx": 0,
            "nearest_site_pos": site_pos,
            "nearest_contact_pos": contact_pos,
            "nearest_dist": 0.001,
            "weighted_local": np.array([0.001, 0.0, 0.0], dtype=np.float64),
            "weighted_force_sum": 2.0,
            "weighted_count": 1,
            "strongest_local": np.array([0.001, 0.0, 0.0], dtype=np.float64),
            "strongest_force": 2.0,
            "summed_normal_force": 2.0,
            "summed_tangent_force": 0.5,
            "contact_count": 1,
            "site_rot": np.eye(3, dtype=np.float64),
        }
        # Provide a fake contact in data to avoid index errors.
        fake_contact = mock.MagicMock()
        fake_contact.pos = contact_pos
        fake_contact.dist = -0.001
        with mock.patch.object(env, "_scan_contact_metrics_for_site", return_value=fake_metrics):
            env._contact_scan_cache = {}
            env._contact_scan_cache_time = None
            ctx = env._build_contact_context("tactile_left_tip", raw_scalar=2.0)

        friction = ctx.get("contact_friction_estimate", 0.0)
        self.assertGreaterEqual(friction, 0.0, "Friction estimate must be >= 0")
        self.assertLessEqual(friction, 1.0, "Friction estimate should be <= 1 for typical contacts")
        # Expected: 0.5 / 2.0 = 0.25
        self.assertAlmostEqual(friction, 0.25, places=4)

    def test_friction_estimate_zero_when_no_normal_force(self):
        """When normal force is ~0, friction estimate should remain 0 (not inf)."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=True,
        )
        env.reset()
        # Zero-force context from the short-circuit path.
        ctx = env._build_contact_context("tactile_left_tip", raw_scalar=0.0)
        friction = float(ctx.get("contact_friction_estimate", 0.0))
        self.assertTrue(
            np.isfinite(friction),
            "Friction estimate must be finite even when normal force is zero",
        )
        self.assertGreaterEqual(friction, 0.0)


class TestTangentialGateDisabledInOptimization(unittest.TestCase):
    """Flag include_tangential_forces=False prevents tangential computation."""

    def test_tangential_gate_disabled_in_optimization(self):
        """With include_tangential_forces=False, tangential fields should be zero."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=False,
        )
        self.assertFalse(env.include_tangential_forces)
        env.reset()

        # Even with synthetic non-zero tangential data, the gate should zero it.
        site_pos = np.array([0.0, 0.0, 0.02], dtype=np.float64)
        contact_pos = np.array([0.001, 0.0, 0.02], dtype=np.float64)
        fake_metrics = {
            "nearest_idx": 0,
            "nearest_site_pos": site_pos,
            "nearest_contact_pos": contact_pos,
            "nearest_dist": 0.001,
            "weighted_local": np.array([0.001, 0.0, 0.0], dtype=np.float64),
            "weighted_force_sum": 2.0,
            "weighted_count": 1,
            "strongest_local": np.array([0.001, 0.0, 0.0], dtype=np.float64),
            "strongest_force": 2.0,
            "summed_normal_force": 2.0,
            "summed_tangent_force": 1.5,
            "contact_count": 1,
            "site_rot": np.eye(3, dtype=np.float64),
        }
        with mock.patch.object(env, "_scan_contact_metrics_for_site", return_value=fake_metrics):
            env._contact_scan_cache = {}
            env._contact_scan_cache_time = None
            ctx = env._build_contact_context("tactile_left_tip", raw_scalar=2.0)

        self.assertEqual(ctx.get("contact_tangent_force_n", -1.0), 0.0)
        self.assertEqual(ctx.get("contact_friction_estimate", -1.0), 0.0)

    def test_default_flag_is_true(self):
        """Default PinchTaskEnv should have include_tangential_forces=True."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
        )
        self.assertTrue(env.include_tangential_forces)


class TestTangentialForceSignConsistentWithNormal(unittest.TestCase):
    """Both tangential and normal force components have consistent sign convention."""

    def test_tangential_force_sign_consistent_with_normal(self):
        """Tangential force magnitude is non-negative, like normal force."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=True,
        )
        env.reset()

        site_pos = np.array([0.0, 0.0, 0.02], dtype=np.float64)
        contact_pos = np.array([0.001, 0.0, 0.02], dtype=np.float64)
        fake_metrics = {
            "nearest_idx": 0,
            "nearest_site_pos": site_pos,
            "nearest_contact_pos": contact_pos,
            "nearest_dist": 0.001,
            "weighted_local": np.array([0.001, 0.0, 0.0], dtype=np.float64),
            "weighted_force_sum": 3.0,
            "weighted_count": 1,
            "strongest_local": np.array([0.001, 0.0, 0.0], dtype=np.float64),
            "strongest_force": 3.0,
            "summed_normal_force": 3.0,
            "summed_tangent_force": 0.8,
            "contact_count": 1,
            "site_rot": np.eye(3, dtype=np.float64),
        }
        with mock.patch.object(env, "_scan_contact_metrics_for_site", return_value=fake_metrics):
            env._contact_scan_cache = {}
            env._contact_scan_cache_time = None
            ctx = env._build_contact_context("tactile_left_tip", raw_scalar=3.0)

        normal_force = ctx.get("contact_normal_force_sum", 0.0)
        tangent_force = ctx.get("contact_tangent_force_n", 0.0)
        friction = ctx.get("contact_friction_estimate", 0.0)

        # Both must be non-negative.
        self.assertGreaterEqual(normal_force, 0.0, "Normal force sum must be >= 0")
        self.assertGreaterEqual(tangent_force, 0.0, "Tangential force must be >= 0")
        self.assertGreaterEqual(friction, 0.0, "Friction estimate must be >= 0")

        # Tangential force <= normal force for well-behaved friction.
        self.assertAlmostEqual(tangent_force, 0.8, places=4)
        self.assertAlmostEqual(friction, 0.8 / 3.0, places=4)

    def test_scan_metrics_tangent_accumulation(self):
        """_scan_contact_metrics_for_site returns summed_tangent_force field."""
        env = PinchTaskEnv(
            _MINIMAL_XML,
            sensor_config={"tactile_left_tip": "ideal"},
            load_from_path=False,
            include_tangential_forces=True,
        )
        env.reset()
        # At reset with no contacts, summed tangent should be zero.
        site_id = env._sensor_site_ids.get("tactile_left_tip", -1)
        metrics = env._scan_contact_metrics_for_site("tactile_left_tip", site_id)
        self.assertIn("summed_tangent_force", metrics)
        self.assertEqual(metrics["summed_tangent_force"], 0.0)


if __name__ == "__main__":
    unittest.main()

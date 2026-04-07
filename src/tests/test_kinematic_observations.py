"""Tests for kinematic observation extraction from PinchTaskEnv.

Role in runtime architecture:
    Verifies that velocity and acceleration observations are correctly extracted
    from MuJoCo state and gated behind the include_kinematics flag.
Key collaborators:
    - `robot_grasp.simulator.pinch_task.PinchTaskEnv`
Invariants and safety constraints:
    - Kinematic observations must not alter existing observation keys.
    - The include_kinematics gate must fully suppress kinematic data when False.
"""

import unittest

import numpy as np

from robot_grasp.simulator.pinch_task import PinchTaskEnv


# Minimal XML with actuated joints for kinematic observation testing.
_KINEMATIC_XML = """\
<mujoco model="kinematic_test">
  <worldbody>
    <body name="finger_left">
      <joint name="left_j1" type="hinge" axis="0 0 1"/>
      <geom name="left_pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
    <body name="finger_right" pos="0.05 0 0">
      <joint name="right_j1" type="hinge" axis="0 0 1"/>
      <geom name="right_pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_right_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <actuator>
    <position name="left_act" joint="left_j1"/>
    <position name="right_act" joint="right_j1"/>
  </actuator>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
    <touch name="tactile_right_tip" site="site_touch_right_tip"/>
  </sensor>
</mujoco>"""

# XML with a free-joint object for 6-DOF velocity testing.
_KINEMATIC_FREE_JOINT_XML = """\
<mujoco model="kinematic_free_joint_test">
  <worldbody>
    <body name="finger_left">
      <joint name="left_j1" type="hinge" axis="0 0 1"/>
      <geom name="left_pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
    <body name="object" pos="0.025 0 0.02">
      <joint name="obj_free" type="free"/>
      <geom name="obj_geom" type="sphere" size="0.005" mass="0.01"/>
    </body>
  </worldbody>
  <actuator>
    <position name="left_act" joint="left_j1"/>
  </actuator>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
  </sensor>
</mujoco>"""

_SENSOR_CFG = {"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"}
_SENSOR_CFG_SINGLE = {"tactile_left_tip": "ideal"}


class TestKinematicObsReturnsExpectedKeys(unittest.TestCase):
    """Validate that kinematic observations contain the required keys."""

    def test_kinematic_obs_returns_expected_keys(self):
        """Observation dict must include __kinematics__ with all sub-keys."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        obs = env.reset()
        self.assertIn("__kinematics__", obs)
        kin = obs["__kinematics__"]
        expected_keys = {
            "joint_velocities",
            "fingertip_accelerations",
            "gripper_closing_velocity",
            "object_velocity",
        }
        self.assertEqual(set(kin.keys()), expected_keys)

    def test_kinematic_obs_step_also_returns_keys(self):
        """Observation dict from step() must also include kinematic keys."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        env.reset()
        obs = env.step()
        self.assertIn("__kinematics__", obs)
        kin = obs["__kinematics__"]
        self.assertIn("joint_velocities", kin)
        self.assertIn("fingertip_accelerations", kin)
        self.assertIn("gripper_closing_velocity", kin)
        self.assertIn("object_velocity", kin)


class TestKinematicObsGateDisabledInOptimization(unittest.TestCase):
    """Validate that kinematic observations are suppressed when include_kinematics=False."""

    def test_kinematic_obs_gate_disabled_in_optimization(self):
        """When include_kinematics=False, __kinematics__ must not appear in obs."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=False,
        )
        obs = env.reset()
        self.assertNotIn("__kinematics__", obs)

    def test_kinematic_obs_gate_disabled_step(self):
        """Gated kinematic observations must stay absent across step calls."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=False,
        )
        env.reset()
        obs = env.step()
        self.assertNotIn("__kinematics__", obs)

    def test_existing_observation_keys_preserved_when_kinematics_enabled(self):
        """Enabling kinematics must not remove any pre-existing observation keys."""
        env_without = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=False,
        )
        obs_without = env_without.reset()
        keys_without = set(obs_without.keys())

        env_with = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        obs_with = env_with.reset()
        keys_with = set(obs_with.keys()) - {"__kinematics__"}

        self.assertTrue(
            keys_without.issubset(keys_with),
            f"Keys missing when kinematics enabled: {keys_without - keys_with}",
        )


class TestZeroVelocityAtRest(unittest.TestCase):
    """Validate that all kinematic values are zero immediately after reset."""

    def test_zero_velocity_at_rest(self):
        """After reset (before any actuation), all velocities must be zero."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        obs = env.reset()
        kin = obs["__kinematics__"]

        # Joint velocities
        jv = kin["joint_velocities"]
        self.assertIsInstance(jv, np.ndarray)
        np.testing.assert_allclose(jv, 0.0, atol=1e-12)

        # Fingertip accelerations
        fa = kin["fingertip_accelerations"]
        self.assertIsInstance(fa, np.ndarray)
        # After mj_forward on a static config, accelerations should be near zero
        # (gravity-induced cacc may be non-zero, so we just check finite).
        self.assertTrue(np.all(np.isfinite(fa)))

        # Gripper closing velocity
        self.assertAlmostEqual(kin["gripper_closing_velocity"], 0.0, places=10)

        # Object velocity (no free joint in this XML)
        ov = kin["object_velocity"]
        self.assertIsInstance(ov, np.ndarray)
        np.testing.assert_allclose(ov, 0.0, atol=1e-12)


class TestObjectVelocity6dofShape(unittest.TestCase):
    """Validate shape and content of object_velocity for free-joint objects."""

    def test_object_velocity_6dof_shape(self):
        """object_velocity must be a 6-element array when a free joint exists."""
        env = PinchTaskEnv(
            _KINEMATIC_FREE_JOINT_XML,
            sensor_config=_SENSOR_CFG_SINGLE,
            load_from_path=False,
            include_kinematics=True,
        )
        obs = env.reset()
        kin = obs["__kinematics__"]
        ov = kin["object_velocity"]
        self.assertIsInstance(ov, np.ndarray)
        self.assertEqual(ov.shape, (6,))
        self.assertTrue(np.all(np.isfinite(ov)))

    def test_object_velocity_zeros_without_free_joint(self):
        """object_velocity must be a 6-element zero array when no free joint exists."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        obs = env.reset()
        kin = obs["__kinematics__"]
        ov = kin["object_velocity"]
        self.assertIsInstance(ov, np.ndarray)
        self.assertEqual(ov.shape, (6,))
        np.testing.assert_allclose(ov, 0.0, atol=1e-12)

    def test_joint_velocities_array_length_matches_actuators(self):
        """joint_velocities array length must match the number of actuators."""
        env = PinchTaskEnv(
            _KINEMATIC_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        obs = env.reset()
        kin = obs["__kinematics__"]
        jv = kin["joint_velocities"]
        self.assertEqual(len(jv), env.model.nu)


if __name__ == "__main__":
    unittest.main()

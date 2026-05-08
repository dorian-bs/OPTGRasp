"""End-to-end headless integration tests for the OPT pipeline.

Role in runtime architecture:
    Exercises the full physics-to-control pipeline without DearPyGui to
    verify that the core simulation, observation, and control paths connect
    correctly in a headless context.
Key collaborators:
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv``
    - ``robot_grasp.robotics.control.pid.PIDController``
Invariants and safety constraints:
    - Observations must be non-zero after stepping with actuation.
    - Controller output must remain bounded by output_limit.
"""

import unittest

import numpy as np
import pytest

from robot_grasp.simulator.pinch_task import PinchTaskEnv
from robot_grasp.robotics.control.pid import PIDController

# Minimal two-finger XML with touch sensors and actuators.
_INTEGRATION_XML = """\
<mujoco model="integration_headless">
  <worldbody>
    <body name="finger_left">
      <joint name="left_j1" type="hinge" axis="0 0 1" damping="0.5"
             range="-1.57 1.57" limited="true"/>
      <geom name="left_pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
    <body name="finger_right" pos="0.05 0 0">
      <joint name="right_j1" type="hinge" axis="0 0 1" damping="0.5"
             range="-1.57 1.57" limited="true"/>
      <geom name="right_pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_right_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <actuator>
    <position name="left_act" joint="left_j1" kp="5" kv="0.5"/>
    <position name="right_act" joint="right_j1" kp="5" kv="0.5"/>
  </actuator>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
    <touch name="tactile_right_tip" site="site_touch_right_tip"/>
  </sensor>
</mujoco>"""

_SENSOR_CFG = {"tactile_left_tip": "ideal", "tactile_right_tip": "ideal"}


@pytest.mark.integration
class TestHeadlessPipelineSteps(unittest.TestCase):
    """Verify that the physics env can be created, reset, and stepped headless."""

    def test_step_produces_finite_observations(self):
        """After reset and multiple steps with actuation, observations are finite."""
        env = PinchTaskEnv(
            _INTEGRATION_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=False,
        )
        obs = env.reset()
        self.assertIsInstance(obs, dict)

        action = np.array([0.5, -0.5])
        for _ in range(10):
            obs = env.step(action=action)

        # All observation values must be finite after stepping.
        for key, value in obs.items():
            if isinstance(value, np.ndarray):
                self.assertTrue(
                    np.all(np.isfinite(value)),
                    f"Non-finite value in obs[{key!r}]",
                )
            elif isinstance(value, (int, float)):
                self.assertTrue(
                    np.isfinite(value),
                    f"Non-finite scalar in obs[{key!r}]",
                )

    def test_observations_are_nonzero_after_actuation(self):
        """Joint positions should change from zero after applying actuation."""
        env = PinchTaskEnv(
            _INTEGRATION_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=True,
        )
        env.reset()

        action = np.array([1.0, -1.0])
        for _ in range(10):
            obs = env.step(action=action)

        # Joint velocities should be nonzero after applying actuation.
        kin = obs.get("__kinematics__", {})
        jv = kin.get("joint_velocities", np.zeros(1))
        self.assertTrue(
            np.any(np.abs(jv) > 1e-12),
            "Joint velocities are still zero after 10 actuated steps",
        )


@pytest.mark.integration
class TestHeadlessControllerOutputBounded(unittest.TestCase):
    """Verify that PID controller output respects output_limit."""

    def test_pid_output_bounded_during_steps(self):
        """PID controller output must stay within [-output_limit, output_limit]."""
        output_limit = 2.0
        controller = PIDController(
            kp=10.0, ki=0.5, kd=0.1,
            setpoint=1.0,
            output_limit=output_limit,
        )

        env = PinchTaskEnv(
            _INTEGRATION_XML,
            sensor_config=_SENSOR_CFG,
            load_from_path=False,
            include_kinematics=False,
        )
        env.reset()

        dt = 0.002
        for step_i in range(10):
            measurement = float(step_i) * 0.1
            output = controller.update(measurement, dt)
            self.assertLessEqual(
                abs(output), output_limit + 1e-9,
                f"Controller output {output} exceeds limit at step {step_i}",
            )
            self.assertTrue(np.isfinite(output), f"Non-finite output at step {step_i}")


if __name__ == "__main__":
    unittest.main()

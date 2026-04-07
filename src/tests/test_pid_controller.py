"""Regression and contract coverage for tests.test_pid_controller.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.control.pid.PIDController`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


import unittest

import numpy as np

from robot_grasp.robotics.control.pid import PIDController
from robot_grasp.robotics.control.mpc import RobustGraspMPC

from _controller_shared_tests import ControllerForceIntentTests


class TestPIDForceIntent(ControllerForceIntentTests, unittest.TestCase):
    """Shared force-intent behavioral tests instantiated for PID."""

    def _make_controller(self, **kwargs):
        kwargs.pop('soft_contact_enable', None)
        kwargs.setdefault('kp', 1.0)
        kwargs.setdefault('ki', 0.0)
        kwargs.setdefault('kd', 0.0)
        kwargs.setdefault('setpoint', 0.0)
        return PIDController(**kwargs)

    def _update(self, ctrl, current_force, dt, target_force):
        return ctrl.update(current_force, dt=dt, target_force=target_force)


class TestPIDControllerBasic(unittest.TestCase):
    """Basic PID convergence and output-limit behavior."""

    def _make_pid(self, kp=2.0, ki=0.5, kd=0.1, setpoint=1.0, **kw):
        return PIDController(kp=kp, ki=ki, kd=kd, setpoint=setpoint, **kw)

    def test_zero_dt_returns_last_output(self):
        """Validate zero dt returns last output."""
        pid = self._make_pid()
        pid.last_output = 0.42
        self.assertAlmostEqual(pid.update(0.5, dt=0.0), 0.42)

    def test_output_stays_within_limit(self):
        """Validate output stays within limit."""
        pid = self._make_pid(kp=50.0, ki=10.0, kd=0.0, setpoint=5.0, output_limit=0.3)
        for _ in range(200):
            pid.update(0.0, dt=0.02)
        self.assertLessEqual(abs(pid.last_output), 0.3 + 1e-9)

    def test_convergence_toward_setpoint(self):
        """Simulate a simple plant: force = last_output * stiffness."""
        pid = self._make_pid(kp=1.5, ki=0.3, kd=0.05, setpoint=1.0, output_limit=2.0, max_velocity=10.0)
        stiffness = 3.0
        force = 0.0
        for _ in range(500):
            output = pid.update(force, dt=0.02)
            force = max(0.0, output * stiffness)
        self.assertAlmostEqual(force, 1.0, delta=0.15)

    def test_setpoint_update_via_target_force_scalar(self):
        """Validate setpoint update via target force scalar."""
        pid = self._make_pid(setpoint=1.0)
        pid.update(0.5, dt=0.02, target_force=2.5)
        self.assertAlmostEqual(pid.setpoint, 2.5)

    def test_setpoint_update_via_target_force_array(self):
        """Validate setpoint update via target force array."""
        pid = self._make_pid(setpoint=1.0)
        pid.update(0.5, dt=0.02, target_force=[3.0, 2.0])
        self.assertAlmostEqual(pid.setpoint, 3.0)

    def test_integral_stays_nonnegative(self):
        """Integral should not go negative (anti-windup clamp)."""
        pid = self._make_pid(kp=0.0, ki=1.0, kd=0.0, setpoint=0.0)
        for _ in range(100):
            pid.update(2.0, dt=0.02)
        self.assertGreaterEqual(pid.integral, 0.0)


class TestPIDControllerSlewLimiting(unittest.TestCase):
    """Verify slew-rate (max_velocity) limiting."""

    def test_output_change_bounded_by_max_velocity(self):
        """Validate output change bounded by max velocity."""
        pid = PIDController(kp=100.0, ki=0.0, kd=0.0, setpoint=5.0,
                            output_limit=10.0, max_velocity=1.0)
        dt = 0.02
        out1 = pid.update(0.0, dt=dt)
        max_step = 1.0 * dt  # max_velocity * dt
        self.assertLessEqual(abs(out1), max_step + 1e-9)


class TestPIDControllerFiltering(unittest.TestCase):
    """Single-stage measurement filtering behavior."""

    def test_measurement_filter_smoothes_step_input(self):
        """Validate measurement filter smoothes step input."""
        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=1.0)
        pid.measurement_alpha = 0.25
        pid.filtered_measurement = 0.0

        pid.update(1.0, dt=0.02)
        self.assertGreater(pid.filtered_measurement, 0.0)
        self.assertLess(pid.filtered_measurement, 1.0)


class TestPIDControllerPhaseHandling(unittest.TestCase):
    """Verify release and pre-contact phase delegation."""

    def test_release_phase_drives_output_negative(self):
        """Negative target should trigger release, pushing output toward negative."""
        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=-1.0, output_limit=0.5)
        pid.release_target_threshold = -1e-6
        for _ in range(100):
            pid.update(0.5, dt=0.02)
        # In release, output should move toward negative (open direction)
        self.assertLess(pid.last_output, 0.1)

    def test_precontact_phase_moves_toward_target(self):
        """Pre-contact with no measured force should close toward target."""
        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=1.0)
        pid.pre_contact_force_threshold = 0.05
        for _ in range(50):
            pid.update(0.0, dt=0.02)
        self.assertGreater(pid.last_output, 0.0)


class TestPIDMPCReleaseParity(unittest.TestCase):
    """Matched release configuration should produce consistent PID/MPC release shaping."""

    @staticmethod
    def _apply_release_settings(controller):
        controller.release_target_threshold = -1e-6
        controller.zero_target_touch_threshold = 0.01
        controller.zero_target_release_open_ratio = 0.02
        controller.release_contact_threshold = 0.10
        controller.release_contact_hysteresis = 0.02
        controller.release_contact_confirm_steps = 3
        controller.release_noise_force_floor = 0.04
        controller.release_contact_filter_alpha = 0.5
        controller.release_contact_velocity_scale = 0.35
        controller.release_hold_nonnegative = True
        controller.release_full_scale_force = 2.0
        controller.release_base_open = 0.20
        controller.release_extra_open = 0.50
        controller.release_curve_gain = 2.5

    def test_release_sequence_matches_mpc_for_same_policy_inputs(self):
        """PID and MPC release shaping should match for identical release policy inputs."""

        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=-0.6, output_limit=0.8, max_velocity=2.5)
        mpc = RobustGraspMPC(output_limit=0.8, max_velocity=2.5, soft_contact_enable=False)

        self._apply_release_settings(pid)
        self._apply_release_settings(mpc)

        noisy_measurements = [0.0, 0.15, 0.0, 0.14, 0.0, 0.13, 0.0, 0.12, 0.0]
        for measured in noisy_measurements:
            pid_out = pid.update(measurement=measured, dt=0.02, target_force=-0.6)
            mpc_out = mpc.update(current_force=measured, dt=0.02, target_force=-0.6)
            self.assertAlmostEqual(pid_out, mpc_out, places=9)

        self.assertEqual(pid._release_contact_state.in_contact, mpc._release_contact_state.in_contact)

    def test_low_positive_precontact_sequence_matches_mpc_under_noise(self):
        """PID and MPC should keep matched low-force pre-contact behavior under noise."""
        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=0.03, output_limit=0.8, max_velocity=2.5)
        mpc = RobustGraspMPC(output_limit=0.8, max_velocity=2.5, soft_contact_enable=False)

        for controller in (pid, mpc):
            controller.pre_contact_force_threshold = 0.05
            controller.zero_target_touch_threshold = 0.01
            controller.low_force_target_threshold = 0.10
            controller.low_force_precontact_output_ratio = 0.18
            controller.pre_contact_velocity_scale = 1.0

        dt = 0.02
        max_step = pid.max_velocity * dt
        prev_pid = float(pid.last_output)
        prev_mpc = float(mpc.last_output)

        noisy_measurements = [0.0, 0.018, 0.0, 0.022, 0.0, 0.04, 0.0, 0.024, 0.0, 0.021]
        for measured in noisy_measurements:
            pid_out = pid.update(measurement=measured, dt=dt, target_force=0.03)
            mpc_out = mpc.update(current_force=measured, dt=dt, target_force=0.03)

            self.assertAlmostEqual(pid_out, mpc_out, places=9)
            self.assertGreaterEqual(pid_out, 0.0)
            self.assertLessEqual(abs(pid_out - prev_pid), max_step + 1e-9)
            self.assertLessEqual(abs(mpc_out - prev_mpc), max_step + 1e-9)

            prev_pid = float(pid_out)
            prev_mpc = float(mpc_out)

class TestPIDControllerComponentDiagnostics(unittest.TestCase):
    """Verify P, I, D diagnostic attributes are populated."""

    def test_diagnostics_populated_after_update(self):
        """Validate diagnostics populated after update."""
        pid = PIDController(kp=1.0, ki=0.5, kd=0.1, setpoint=1.0)
        # Get into tracking phase (force > pre_contact threshold)
        pid.update(0.5, dt=0.02)
        pid.update(0.5, dt=0.02)
        self.assertIsInstance(pid.last_p, float)
        self.assertIsInstance(pid.last_i, float)
        self.assertIsInstance(pid.last_d, float)
        self.assertIsInstance(pid.last_error, float)


if __name__ == "__main__":
    unittest.main()

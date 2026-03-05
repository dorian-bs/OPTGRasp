"""Unit tests for PIDController force control logic."""

import unittest

import numpy as np

from robot_grasp.control.feedback.pid import PIDController


class TestPIDControllerBasic(unittest.TestCase):
    """Basic PID convergence and output-limit behavior."""

    def _make_pid(self, kp=2.0, ki=0.5, kd=0.1, setpoint=1.0, **kw):
        return PIDController(kp=kp, ki=ki, kd=kd, setpoint=setpoint, **kw)

    def test_zero_dt_returns_last_output(self):
        pid = self._make_pid()
        pid.last_output = 0.42
        self.assertAlmostEqual(pid.update(0.5, dt=0.0), 0.42)

    def test_output_stays_within_limit(self):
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
        pid = self._make_pid(setpoint=1.0)
        pid.update(0.5, dt=0.02, target_force=2.5)
        self.assertAlmostEqual(pid.setpoint, 2.5)

    def test_setpoint_update_via_target_force_array(self):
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
        pid = PIDController(kp=100.0, ki=0.0, kd=0.0, setpoint=5.0,
                            output_limit=10.0, max_velocity=1.0)
        dt = 0.02
        out1 = pid.update(0.0, dt=dt)
        max_step = 1.0 * dt  # max_velocity * dt
        self.assertLessEqual(abs(out1), max_step + 1e-9)


class TestPIDControllerContactDetection(unittest.TestCase):
    """Hysteresis-based contact state transitions."""

    def test_enters_contact_above_on_threshold(self):
        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=1.0)
        pid.contact_on_threshold = 0.08
        pid.contact_off_threshold = 0.04
        pid.contact_state = False
        # Force above on_threshold → contact=True
        pid.update(0.12, dt=0.02)
        # filtered_measurement may not exceed threshold after one step due to alpha,
        # but after several steps it should
        for _ in range(20):
            pid.update(0.12, dt=0.02)
        self.assertTrue(pid.contact_state)

    def test_leaves_contact_below_off_threshold(self):
        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=1.0)
        pid.contact_state = True
        pid.filtered_measurement = 0.10
        # Drive measurement below off_threshold
        for _ in range(50):
            pid.update(0.01, dt=0.02)
        self.assertFalse(pid.contact_state)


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


class TestPIDControllerComponentDiagnostics(unittest.TestCase):
    """Verify P, I, D diagnostic attributes are populated."""

    def test_diagnostics_populated_after_update(self):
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

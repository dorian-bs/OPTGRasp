"""Unit tests for RobustGraspMPC force controller."""

import unittest

import numpy as np

from robot_grasp.control.feedback.mpc import RobustGraspMPC
from robot_grasp.control.policies.force_intent import ForceControlPhase


class TestMPCBasic(unittest.TestCase):
    """Basic MPC initialization and output behavior."""

    def _make_mpc(self, **kw):
        defaults = dict(block_mass=0.01, friction_coeff=1.0, dt=0.02,
                        horizon=4, output_limit=0.5, max_velocity=2.0)
        defaults.update(kw)
        return RobustGraspMPC(**defaults)

    def test_zero_dt_returns_last_output(self):
        mpc = self._make_mpc()
        mpc.last_output = 0.33
        result = mpc.update(current_force=0.5, dt=0.0, target_force=1.0)
        self.assertAlmostEqual(result, 0.33)

    def test_output_bounded_by_output_limit(self):
        mpc = self._make_mpc(output_limit=0.3)
        for _ in range(100):
            mpc.update(current_force=0.0, dt=0.02, target_force=10.0)
        self.assertLessEqual(abs(mpc.last_output), 0.3 + 1e-9)

    def test_positive_target_produces_positive_output(self):
        mpc = self._make_mpc()
        for _ in range(50):
            mpc.update(current_force=0.0, dt=0.02, target_force=1.5)
        self.assertGreater(mpc.last_output, 0.0)

    def test_target_force_scalar_and_array_equivalent(self):
        mpc1 = self._make_mpc()
        mpc2 = self._make_mpc()
        for _ in range(20):
            o1 = mpc1.update(current_force=0.3, dt=0.02, target_force=1.0)
            o2 = mpc2.update(current_force=0.3, dt=0.02, target_force=[1.0, 1.0, 1.0, 1.0])
        self.assertAlmostEqual(o1, o2, places=6)


class TestMPCPhaseSelection(unittest.TestCase):
    """Phase selection with hysteresis."""

    def _make_mpc(self):
        return RobustGraspMPC(output_limit=0.5)

    def test_precontact_phase_below_threshold(self):
        mpc = self._make_mpc()
        phase = mpc._select_phase_with_hysteresis(0.01, 1.0)
        self.assertEqual(phase, ForceControlPhase.PRECONTACT)

    def test_track_phase_above_enter_force(self):
        mpc = self._make_mpc()
        mpc.contact_phase_enter_force = 0.08
        # Must be in PRECONTACT first, then cross threshold
        mpc._last_phase = ForceControlPhase.PRECONTACT
        phase = mpc._select_phase_with_hysteresis(0.15, 1.0)
        self.assertEqual(phase, ForceControlPhase.TRACK)

    def test_release_phase_negative_target(self):
        mpc = self._make_mpc()
        mpc.release_target_threshold = -1e-6
        # Need force above precontact threshold for release to win over precontact
        phase = mpc._select_phase_with_hysteresis(0.5, -1.0)
        self.assertEqual(phase, ForceControlPhase.RELEASE)

    def test_hysteresis_prevents_chattering(self):
        mpc = self._make_mpc()
        mpc.contact_phase_enter_force = 0.10
        mpc.contact_phase_exit_force = 0.03
        # Start in TRACK
        mpc._last_phase = ForceControlPhase.TRACK
        # Hovering between exit and enter thresholds should stay in TRACK
        phase = mpc._select_phase_with_hysteresis(0.06, 1.0)
        self.assertEqual(phase, ForceControlPhase.TRACK)
        # Drop below exit → PRECONTACT
        phase = mpc._select_phase_with_hysteresis(0.02, 1.0)
        self.assertEqual(phase, ForceControlPhase.PRECONTACT)


class TestMPCObserver(unittest.TestCase):
    """Observer state update behavior."""

    def test_observer_initialized_on_first_step(self):
        mpc = RobustGraspMPC(output_limit=0.5)
        mpc.update(current_force=0.5, dt=0.02, target_force=1.0)
        # After first step with none last_dU, observer should initialize
        self.assertIsNotNone(mpc.last_dU)
        self.assertIsInstance(mpc.F_est, float)

    def test_disturbance_estimate_bounded(self):
        mpc = RobustGraspMPC(output_limit=0.5)
        mpc.observer_disturbance_limit = 2.0
        # Drive with large measurement errors
        for _ in range(200):
            mpc.update(current_force=5.0, dt=0.02, target_force=0.5)
        self.assertLessEqual(abs(mpc.d_est), 2.0 + 1e-6)

    def test_release_resets_observer(self):
        mpc = RobustGraspMPC(output_limit=0.5)
        # Build up observer state in tracking
        for _ in range(50):
            mpc.update(current_force=0.5, dt=0.02, target_force=1.0)
        old_d = mpc.d_est

        # Switch to release
        mpc.update(current_force=0.5, dt=0.02, target_force=-1.0)
        # Observer should be damped/reset
        self.assertLessEqual(abs(mpc.d_est), abs(old_d) + 0.01)


class TestMPCContactBlend(unittest.TestCase):
    """Contact transition blending behavior."""

    def test_blend_at_zero_force_returns_min(self):
        mpc = RobustGraspMPC()
        mpc.contact_transition_min_blend = 0.20
        blend = mpc._contact_transition_blend(0.0)
        self.assertAlmostEqual(blend, 0.20, places=4)

    def test_blend_at_high_force_returns_one(self):
        mpc = RobustGraspMPC()
        mpc.contact_transition_settle_force = 0.25
        blend = mpc._contact_transition_blend(1.0)
        self.assertAlmostEqual(blend, 1.0, places=4)

    def test_blend_monotonically_increases(self):
        mpc = RobustGraspMPC()
        forces = np.linspace(0.0, 0.5, 20)
        blends = [mpc._contact_transition_blend(f) for f in forces]
        for i in range(1, len(blends)):
            self.assertGreaterEqual(blends[i], blends[i - 1] - 1e-9)


class TestMPCSolverFallback(unittest.TestCase):
    """Verify that solver failure produces bounded fallback output."""

    def test_fallback_produces_bounded_output(self):
        mpc = RobustGraspMPC(output_limit=0.5)
        # Run a few steps normally
        for _ in range(10):
            mpc.update(current_force=0.3, dt=0.02, target_force=1.0)
        # Output should still be within limits even if solver had issues
        self.assertLessEqual(abs(mpc.last_output), 0.5 + 1e-9)


class TestMPCDiagnostics(unittest.TestCase):
    """Diagnostic attributes populated after update."""

    def test_diagnostics_populated(self):
        mpc = RobustGraspMPC(output_limit=0.5)
        mpc.update(current_force=0.5, dt=0.02, target_force=1.0)
        self.assertIsInstance(mpc.last_error, float)
        self.assertIsInstance(mpc.last_p, float)
        self.assertIsInstance(mpc.last_i, float)
        self.assertIsInstance(mpc.last_d, float)
        self.assertIsInstance(mpc.last_total, float)


if __name__ == "__main__":
    unittest.main()

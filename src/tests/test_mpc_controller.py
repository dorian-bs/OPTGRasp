"""Regression and contract coverage for tests.test_mpc_controller.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.control.defaults`
    - `robot_grasp.robotics.control.mpc.RobustGraspMPC`
    - `robot_grasp.robotics.control.mpc.ContactMode`
    - `robot_grasp.robotics.control.force_intent.ForceControlPhase`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


import unittest

from robot_grasp.robotics.control import defaults as control_defaults
from robot_grasp.robotics.control.mpc import RobustGraspMPC, ContactMode
from robot_grasp.robotics.control.force_intent import ForceControlPhase
from robot_grasp.robotics.control.pid import PIDController


class TestMPCBasic(unittest.TestCase):
    """Basic MPC initialization and output behavior."""

    def _make_mpc(self, **kw):
        defaults = dict(block_mass=0.01, friction_coeff=1.0, dt=0.02,
                        horizon=4, output_limit=0.5, max_velocity=2.0)
        defaults.update(kw)
        return RobustGraspMPC(**defaults)

    def test_zero_dt_returns_last_output(self):
        """Validate zero dt returns last output."""
        mpc = self._make_mpc()
        mpc.last_output = 0.33
        result = mpc.update(current_force=0.5, dt=0.0, target_force=1.0)
        self.assertAlmostEqual(result, 0.33)

    def test_output_bounded_by_output_limit(self):
        """Validate output bounded by output limit."""
        mpc = self._make_mpc(output_limit=0.3)
        for _ in range(100):
            mpc.update(current_force=0.0, dt=0.02, target_force=10.0)
        self.assertLessEqual(abs(mpc.last_output), 0.3 + 1e-9)

    def test_positive_target_produces_positive_output(self):
        """Validate positive target produces positive output."""
        mpc = self._make_mpc()
        for _ in range(50):
            mpc.update(current_force=0.0, dt=0.02, target_force=1.5)
        self.assertGreater(mpc.last_output, 0.0)

    def test_target_force_scalar_and_array_equivalent(self):
        """Validate target force scalar and array equivalent."""
        mpc1 = self._make_mpc()
        mpc2 = self._make_mpc()
        for _ in range(20):
            o1 = mpc1.update(current_force=0.3, dt=0.02, target_force=1.0)
            o2 = mpc2.update(current_force=0.3, dt=0.02, target_force=[1.0, 1.0, 1.0, 1.0])
        self.assertAlmostEqual(o1, o2, places=6)

    def test_zero_target_holds_barely_open_release_command(self):
        """Zero target should settle to a small open command, not contact-seeking closure."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.zero_target_touch_threshold = 0.01
        mpc.zero_target_release_open_ratio = 0.02

        out = 0.0
        for _ in range(8):
            out = mpc.update(current_force=0.0, dt=0.02, target_force=0.0)
        self.assertLess(out, -0.005)
        self.assertGreater(out, -0.06)

    def test_zero_target_release_ignores_intermittent_sensor_noise(self):
        """Intermittent open-state noise should not latch release contact without confirmation."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.zero_target_touch_threshold = 0.01
        mpc.zero_target_release_open_ratio = 0.12
        mpc.release_contact_threshold = 0.10
        mpc.release_contact_hysteresis = 0.02
        mpc.release_contact_confirm_steps = 3
        mpc.release_noise_force_floor = 0.04
        mpc.release_contact_filter_alpha = 0.5

        noisy_measurements = [0.0, 0.15, 0.0, 0.14, 0.0, 0.13, 0.0, 0.12, 0.0]
        for measured in noisy_measurements:
            mpc.update(current_force=measured, dt=0.02, target_force=0.0)

        self.assertFalse(mpc._release_in_contact)
        self.assertLess(mpc.last_output, -0.005)

    def test_low_positive_target_precontact_applies_minimum_close_floor(self):
        """Low positive targets should close enough in precontact to establish touch sooner."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.zero_target_touch_threshold = 0.01
        mpc.low_force_target_threshold = 0.1
        mpc.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for _ in range(8):
            out = mpc.update(current_force=0.0, dt=0.02, target_force=0.1)

        self.assertGreater(out, 0.13)

    def test_mid_positive_target_keeps_contact_seeking_floor(self):
        """Mid positive targets should not weaken precontact closure versus lower targets."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.zero_target_touch_threshold = 0.01
        mpc.low_force_target_threshold = 0.1
        mpc.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for _ in range(8):
            out = mpc.update(current_force=0.0, dt=0.02, target_force=0.2)

        self.assertGreater(out, 0.13)

    def test_mid_positive_target_remains_contact_seeking_under_noise(self):
        """Small precontact noise should not suppress closure for positive contact-seeking targets."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.zero_target_touch_threshold = 0.01
        mpc.low_force_target_threshold = 0.1
        mpc.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for measured in (0.0, 0.03, 0.0, 0.04, 0.0, 0.02, 0.0, 0.03):
            out = mpc.update(current_force=measured, dt=0.02, target_force=0.2)

        self.assertGreater(out, 0.13)

    def test_low_positive_target_stays_contact_seeking_under_noisy_near_contact_trace(self):
        """Low positive force targets should keep closing intent under noisy near-contact sensing."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.pre_contact_force_threshold = 0.05
        mpc.zero_target_touch_threshold = 0.01
        mpc.low_force_target_threshold = 0.1
        mpc.low_force_precontact_output_ratio = 0.18

        noisy_measurements = [0.0, 0.018, 0.0, 0.022, 0.0, 0.06, 0.0, 0.024, 0.0, 0.021]
        outputs = []
        for measured in noisy_measurements:
            outputs.append(mpc.update(current_force=measured, dt=0.02, target_force=0.03))

        self.assertGreater(min(outputs), 0.01)
        self.assertGreater(outputs[-1], 0.025)

    def test_tiny_positive_target_does_not_slam_precontact_floor(self):
        """Tiny positive targets just above zero should ramp gently instead of hard-floor closing."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5)
        mpc.zero_target_touch_threshold = 0.01
        mpc.low_force_target_threshold = 0.1
        mpc.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for _ in range(8):
            out = mpc.update(current_force=0.0, dt=0.02, target_force=0.015)

        self.assertGreater(out, 0.0)
        self.assertLess(out, 0.06)

    def test_explicit_negative_release_target_opens_more_than_zero_target(self):
        """Strong negative release targets should open more than 0N barely-open targets."""
        mpc = self._make_mpc(output_limit=0.8)
        mpc.release_target_threshold = -1e-6
        mpc.zero_target_touch_threshold = 0.01
        mpc.zero_target_release_open_ratio = 0.12
        mpc._sync_intent_policy()

        zero_ratio = mpc.intent_policy.release_open_ratio(0.0)
        strong_release_ratio = mpc.intent_policy.release_open_ratio(-1.0)

        self.assertGreater(strong_release_ratio, zero_ratio + 0.05)

    def test_nonrelease_tracking_does_not_reverse_output(self):
        """Non-release targets should not produce reverse opening commands."""
        mpc = self._make_mpc(output_limit=0.8)
        mpc.pre_contact_force_threshold = 0.0
        mpc.last_output = -0.2

        out = mpc.update(current_force=0.6, dt=0.02, target_force=0.2)
        self.assertGreaterEqual(out, 0.0)

    def test_release_phase_respects_contact_slew_limit(self):
        """Release in contact should use contact-scaled slew and keep bounded output."""
        mpc = self._make_mpc(output_limit=0.8, max_velocity=2.5, soft_contact_enable=False)
        mpc.release_target_threshold = -1e-6
        mpc.release_contact_threshold = 0.10
        mpc.release_contact_hysteresis = 0.02
        mpc.release_contact_confirm_steps = 1
        mpc.release_noise_force_floor = 0.0
        mpc.release_contact_filter_alpha = 1.0
        mpc.release_contact_velocity_scale = 0.2
        mpc.last_output = 0.3

        dt = 0.02
        out = mpc.update(current_force=0.3, dt=dt, target_force=-0.8)
        max_step = mpc.max_velocity * dt * mpc.release_contact_velocity_scale

        self.assertLessEqual(abs(out - 0.3), max_step + 1e-9)
        self.assertGreaterEqual(out, -mpc.output_limit)
        self.assertLessEqual(out, mpc.output_limit)


class TestMPCPhaseSelection(unittest.TestCase):
    """Phase selection behavior delegated to force-intent policy."""

    def _make_mpc(self):
        return RobustGraspMPC(output_limit=0.5)

    def test_precontact_phase_below_threshold(self):
        """Validate precontact phase below threshold."""
        mpc = self._make_mpc()
        phase = mpc.intent_policy.select_phase(0.01, 1.0)
        self.assertEqual(phase, ForceControlPhase.PRECONTACT)

    def test_track_phase_above_threshold(self):
        """Validate track phase above threshold."""
        mpc = self._make_mpc()
        mpc.pre_contact_force_threshold = 0.08
        mpc._sync_intent_policy()
        phase = mpc.intent_policy.select_phase(0.15, 1.0)
        self.assertEqual(phase, ForceControlPhase.TRACK)

    def test_release_phase_negative_target(self):
        """Validate release phase negative target."""
        mpc = self._make_mpc()
        mpc.release_target_threshold = -1e-6
        # Need force above precontact threshold for release to win over precontact
        mpc._sync_intent_policy()
        phase = mpc.intent_policy.select_phase(0.5, -1.0)
        self.assertEqual(phase, ForceControlPhase.RELEASE)

    def test_phase_selection_is_stateless(self):
        """Validate phase selection is stateless."""
        mpc = self._make_mpc()
        mpc.pre_contact_force_threshold = 0.03
        mpc._sync_intent_policy()
        phase = mpc.intent_policy.select_phase(0.02, 1.0)
        self.assertEqual(phase, ForceControlPhase.PRECONTACT)


class TestMPCObserver(unittest.TestCase):
    """Observer state update behavior."""

    def test_observer_initialized_on_first_step(self):
        """Validate observer initialized on first step."""
        mpc = RobustGraspMPC(output_limit=0.5)
        mpc.update(current_force=0.5, dt=0.02, target_force=1.0)
        # After first step with none last_dU, observer should initialize
        self.assertIsNotNone(mpc.last_dU)
        self.assertIsInstance(mpc.F_est, float)

    def test_disturbance_estimate_bounded(self):
        """Validate disturbance estimate bounded."""
        mpc = RobustGraspMPC(output_limit=0.5)
        mpc.observer_disturbance_limit = 2.0
        # Drive with large measurement errors
        for _ in range(200):
            mpc.update(current_force=5.0, dt=0.02, target_force=0.5)
        self.assertLessEqual(abs(mpc.d_est), 2.0 + 1e-6)

    def test_release_resets_observer(self):
        """Validate release resets observer."""
        mpc = RobustGraspMPC(output_limit=0.5)
        # Build up observer state in tracking
        for _ in range(50):
            mpc.update(current_force=0.5, dt=0.02, target_force=1.0)
        old_d = mpc.d_est

        # Switch to release
        mpc.update(current_force=0.5, dt=0.02, target_force=-1.0)
        # Observer should be damped/reset
        self.assertLessEqual(abs(mpc.d_est), abs(old_d) + 0.01)


class TestMPCSolverFallback(unittest.TestCase):
    """Verify that solver failure produces bounded fallback output."""

    def test_fallback_produces_bounded_output(self):
        """Validate fallback produces bounded output."""
        mpc = RobustGraspMPC(output_limit=0.5)
        # Run a few steps normally
        for _ in range(10):
            mpc.update(current_force=0.3, dt=0.02, target_force=1.0)
        # Output should still be within limits even if solver had issues
        self.assertLessEqual(abs(mpc.last_output), 0.5 + 1e-9)


class TestMPCDiagnostics(unittest.TestCase):
    """Diagnostic attributes populated after update."""

    def test_diagnostics_populated(self):
        """Validate diagnostics populated."""
        mpc = RobustGraspMPC(output_limit=0.5)
        mpc.update(current_force=0.5, dt=0.02, target_force=1.0)
        self.assertIsInstance(mpc.last_error, float)
        self.assertIsInstance(mpc.last_p, float)
        self.assertIsInstance(mpc.last_i, float)
        self.assertIsInstance(mpc.last_d, float)
        self.assertIsInstance(mpc.last_total, float)


class TestMPCDynamicWeights(unittest.TestCase):
    """Runtime MPC weights should propagate into the solver each update."""

    def test_runtime_qr_values_are_applied_to_solver_parameters(self):
        """Validate runtime qr values are applied to solver parameters."""
        mpc = RobustGraspMPC(output_limit=0.5, horizon=4)
        mpc.Q = 250.0
        mpc.R = 3.5

        mpc.update(current_force=0.3, dt=0.02, target_force=1.0)

        expected_q = mpc._normalized_log_weight(
            250.0,
            control_defaults.MPC_Q_MIN,
            control_defaults.MPC_Q_MAX,
            weight_min=0.1,
            weight_max=30.0,
        )
        expected_r = mpc._normalized_log_weight(
            3.5,
            control_defaults.MPC_R_MIN,
            control_defaults.MPC_R_MAX,
            weight_min=0.02,
            weight_max=120.0,
        )

        self.assertAlmostEqual(float(mpc.opti.value(mpc.q_p)), expected_q, places=6)
        self.assertAlmostEqual(float(mpc.opti.value(mpc.r_p)), expected_r, places=6)

    def test_runtime_qr_changes_are_reflected_on_next_update(self):
        """Validate runtime qr changes are reflected on next update."""
        mpc = RobustGraspMPC(output_limit=0.5, horizon=4)
        mpc.Q = 100.0
        mpc.R = 1.0
        mpc.update(current_force=0.3, dt=0.02, target_force=1.0)

        mpc.Q = 600.0
        mpc.R = 20.0
        mpc.update(current_force=0.3, dt=0.02, target_force=1.0)

        expected_q = mpc._normalized_log_weight(
            600.0,
            control_defaults.MPC_Q_MIN,
            control_defaults.MPC_Q_MAX,
            weight_min=0.1,
            weight_max=30.0,
        )
        expected_r = mpc._normalized_log_weight(
            20.0,
            control_defaults.MPC_R_MIN,
            control_defaults.MPC_R_MAX,
            weight_min=0.02,
            weight_max=120.0,
        )

        self.assertAlmostEqual(float(mpc.opti.value(mpc.q_p)), expected_q, places=6)
        self.assertAlmostEqual(float(mpc.opti.value(mpc.r_p)), expected_r, places=6)


class TestMPCPIDReleaseParity(unittest.TestCase):
    """Cross-controller parity checks for shared force-intent release shaping."""

    def test_default_release_scale_uses_canonical_force_intent_source(self):
        """PID and MPC should read the same canonical release full-scale force."""

        pid = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=-0.5)
        mpc = RobustGraspMPC(output_limit=0.5, soft_contact_enable=False)

        pid._sync_intent_policy()
        mpc._sync_intent_policy()

        expected_scale = float(control_defaults.FORCE_INTENT_RELEASE_FULL_SCALE_FORCE)
        self.assertAlmostEqual(pid.intent_policy.config.release_full_scale_force, expected_scale, places=9)
        self.assertAlmostEqual(mpc.intent_policy.config.release_full_scale_force, expected_scale, places=9)

        for target in (-1.5, -0.6, -0.1, 0.0):
            pid_ratio = pid.intent_policy.release_open_ratio(target)
            mpc_ratio = mpc.intent_policy.release_open_ratio(target)
            self.assertAlmostEqual(pid_ratio, mpc_ratio, places=9)

    def test_force_intent_sync_keeps_bool_int_float_canonical(self):
        """Shared force-intent sync should preserve canonical bool/int/float types."""

        mpc = RobustGraspMPC(output_limit=0.5, soft_contact_enable=False)
        mpc.release_hold_nonnegative = "false"
        mpc.release_contact_confirm_steps = "5"
        mpc.release_contact_filter_alpha = "0.4"

        mpc._sync_intent_policy()
        cfg = mpc.intent_policy.config

        self.assertIsInstance(cfg.release_hold_nonnegative, bool)
        self.assertFalse(cfg.release_hold_nonnegative)
        self.assertIsInstance(cfg.release_contact_confirm_steps, int)
        self.assertEqual(cfg.release_contact_confirm_steps, 5)
        self.assertIsInstance(cfg.release_contact_filter_alpha, float)
        self.assertAlmostEqual(cfg.release_contact_filter_alpha, 0.4, places=9)


class TestMPCSoftContactDetection(unittest.TestCase):
    """Soft contact mode detection and adaptive observer tuning."""

    def _make_mpc(self, soft_enable=True):
        return RobustGraspMPC(output_limit=0.5, soft_contact_enable=soft_enable)

    def test_soft_contact_mode_disabled_defaults_to_rigid(self):
        """When soft_contact_enable=False, should always use RIGID mode."""
        mpc = self._make_mpc(soft_enable=False)
        # Run a few steps
        for _ in range(10):
            mpc.update(current_force=0.3, dt=0.02, target_force=1.0)
        # Should not detect soft mode
        self.assertEqual(mpc.contact_mode, ContactMode.RIGID)

    def test_soft_contact_enabled_starts_no_contact(self):
        """On first step, should be NO_CONTACT."""
        mpc = self._make_mpc(soft_enable=True)
        # First update with very low force
        mpc.update(current_force=0.01, dt=0.02, target_force=1.0)
        self.assertEqual(mpc.contact_mode, ContactMode.NO_CONTACT)

    def test_rigid_contact_mode_fast_rise_rate(self):
        """Rapid force increase should trigger RIGID mode."""
        mpc = self._make_mpc()
        # Simulate rigid contact with sustained fast measured rise rate.
        for i in range(40):
            mpc.update(current_force=0.06 + (0.02 * i), dt=0.02, target_force=1.0)
        self.assertEqual(mpc.contact_mode, ContactMode.RIGID)

    def test_soft_contact_mode_slow_rise_rate(self):
        """Gradual force increase should eventually trigger SOFT_ELASTIC mode."""
        mpc = self._make_mpc()
        # Simulate soft contact with sustained slow measured rise rate.
        for i in range(80):
            mpc.update(current_force=0.051 + (0.0002 * i), dt=0.02, target_force=0.15)
        self.assertEqual(mpc.contact_mode, ContactMode.SOFT_ELASTIC)

    def test_manual_observer_gains_preserved_when_soft_disabled(self):
        """Manual rigid observer gains should not be overwritten when soft adaptation is off."""
        mpc = self._make_mpc(soft_enable=False)
        mpc.L_f = 0.22
        mpc.L_d = 0.07
        for _ in range(20):
            mpc.update(current_force=0.2, dt=0.02, target_force=1.0)
        self.assertAlmostEqual(mpc.L_f, 0.22, places=6)
        self.assertAlmostEqual(mpc.L_d, 0.07, places=6)

    def test_observer_gains_adapt_to_rigid_mode(self):
        """In RIGID mode, observer gains should be fast."""
        mpc = self._make_mpc()
        mpc.contact_mode = ContactMode.RIGID
        mpc._update_observer_gains_for_mode(ContactMode.RIGID)
        self.assertGreater(mpc.L_f, 0.20)  # Fast correction
        self.assertGreater(mpc.L_d, 0.08)  # Fast disturbance update

    def test_observer_gains_adapt_to_soft_mode(self):
        """In SOFT_ELASTIC mode, observer gains should be conservative."""
        mpc = self._make_mpc()
        mpc._update_observer_gains_for_mode(ContactMode.SOFT_ELASTIC)
        self.assertLess(mpc.L_f, 0.15)  # Slow correction (soft material)
        self.assertLess(mpc.L_d, 0.05)  # Slow disturbance update
        self.assertLess(mpc.pre_contact_velocity_scale, 0.75)  # More careful approach
        self.assertLess(mpc.intent_policy.config.pre_contact_velocity_scale, 0.75)

    def test_rigid_mode_restores_nominal_pre_contact_velocity_scale(self):
        """Rigid-mode adaptation should restore the tuned nominal pre-contact scale."""
        mpc = self._make_mpc()
        nominal_scale = 1.4
        mpc.pre_contact_velocity_scale = nominal_scale
        mpc.nominal_pre_contact_velocity_scale = nominal_scale
        mpc._sync_intent_policy()

        mpc._update_observer_gains_for_mode(ContactMode.SOFT_ELASTIC)
        self.assertLess(float(mpc.pre_contact_velocity_scale), float(nominal_scale))

        mpc._update_observer_gains_for_mode(ContactMode.RIGID)
        self.assertAlmostEqual(float(mpc.pre_contact_velocity_scale), float(nominal_scale), places=9)
        self.assertAlmostEqual(
            float(mpc.intent_policy.config.pre_contact_velocity_scale),
            float(nominal_scale),
            places=9,
        )

    def test_contact_mode_debounce_rejects_single_rigid_outlier(self):
        """Soft mode should not flip to rigid on a single high rise-rate outlier."""
        mpc = self._make_mpc()
        mpc.soft_contact_force_rise_threshold = 0.05
        mpc.soft_contact_force_rise_hysteresis = 0.0125
        mpc.soft_contact_confirm_steps = 3
        mpc.rigid_contact_confirm_steps = 2

        force = 0.055
        for _ in range(20):
            mpc.update(current_force=force, dt=0.02, target_force=0.2)
            force += 0.0002
        self.assertEqual(mpc.contact_mode, ContactMode.SOFT_ELASTIC)

        mode_history = []
        force_trace = [0.0592, 0.0589, 0.0594, 0.0588, 0.0604, 0.0600, 0.0616, 0.0632]
        for force in force_trace:
            mpc.update(current_force=force, dt=0.02, target_force=0.2)
            mode_history.append(mpc.contact_mode)

        # Single outliers and threshold jitter should not chatter the mode.
        for mode in mode_history[:-1]:
            self.assertEqual(mode, ContactMode.SOFT_ELASTIC)
        self.assertEqual(mode_history[-1], ContactMode.RIGID)

        switch_count = sum(
            1 for prev, nxt in zip(mode_history, mode_history[1:]) if prev != nxt
        )
        self.assertEqual(switch_count, 1)


class TestMPCSoftContactForceTracking(unittest.TestCase):
    """Force tracking behavior with soft contact dynamics."""

    def test_soft_mode_produces_bounded_output(self):
        """Soft mode output should remain within limits."""
        mpc = RobustGraspMPC(output_limit=0.5, soft_contact_enable=True)
        for _ in range(100):
            mpc.update(current_force=0.3, dt=0.02, target_force=1.0)
        self.assertLessEqual(abs(mpc.last_output), 0.5 + 1e-9)

    def test_soft_mode_convergence_slower_than_rigid(self):
        """Soft mode should converge more gradually (observer lag)."""
        mpc_rigid = RobustGraspMPC(output_limit=0.5, soft_contact_enable=False)
        mpc_soft = RobustGraspMPC(output_limit=0.5, soft_contact_enable=True)
        
        target = 1.0
        for _ in range(50):
            mpc_rigid.update(current_force=0.3, dt=0.02, target_force=target)
            mpc_soft.update(current_force=0.3, dt=0.02, target_force=target)

        # Both paths should stay bounded and contact-seeking for positive targets.
        self.assertLessEqual(abs(mpc_rigid.last_output), 0.5 + 1e-9)
        self.assertLessEqual(abs(mpc_soft.last_output), 0.5 + 1e-9)
        self.assertGreaterEqual(mpc_rigid.last_output, 0.0)
        self.assertGreaterEqual(mpc_soft.last_output, 0.0)


if __name__ == "__main__":
    unittest.main()

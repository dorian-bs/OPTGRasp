"""Shared behavioral tests for PID and MPC force-intent control.

Role in runtime architecture:
    Provides a single source of truth for the 9 force-intent behavioral tests
    that must hold identically for both PID and MPC controllers.
Key collaborators:
    - ``test_mpc_controller.TestMPCForceIntent``
    - ``test_pid_controller.TestPIDForceIntent``
Invariants and safety constraints:
    - Subclasses must implement ``_make_controller`` and ``_update`` to bind
      controller-specific construction and update calling conventions.
"""


class ControllerForceIntentTests:
    """Shared behavioral tests for PID and MPC controllers.

    Subclasses must implement:
        _make_controller(**kwargs) -> controller
        _update(controller, current_force, dt, target_force) -> output
    """

    # ------------------------------------------------------------------
    # Zero-target / release-shaping tests
    # ------------------------------------------------------------------

    def test_zero_target_holds_barely_open_release_command(self):
        """Zero target should settle to a small open command, not contact-seeking closure."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.zero_target_release_open_ratio = 0.02

        out = 0.0
        for _ in range(8):
            out = self._update(ctrl, current_force=0.0, dt=0.02, target_force=0.0)
        self.assertLess(out, -0.005)
        self.assertGreater(out, -0.06)

    def test_zero_target_release_ignores_intermittent_sensor_noise(self):
        """Intermittent open-state noise should not latch release contact without confirmation."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.zero_target_release_open_ratio = 0.12
        ctrl.release_contact_threshold = 0.10
        ctrl.release_contact_hysteresis = 0.02
        ctrl.release_contact_confirm_steps = 3
        ctrl.release_noise_force_floor = 0.04
        ctrl.release_contact_filter_alpha = 0.5

        noisy_measurements = [0.0, 0.15, 0.0, 0.14, 0.0, 0.13, 0.0, 0.12, 0.0]
        for measured in noisy_measurements:
            self._update(ctrl, current_force=measured, dt=0.02, target_force=0.0)

        self.assertFalse(ctrl._release_contact_state.in_contact)
        self.assertLess(ctrl.last_output, -0.005)

    # ------------------------------------------------------------------
    # Low / mid positive target pre-contact shaping
    # ------------------------------------------------------------------

    def test_low_positive_target_precontact_applies_minimum_close_floor(self):
        """Low positive targets should close enough in precontact to establish touch sooner."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.low_force_target_threshold = 0.1
        ctrl.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for _ in range(8):
            out = self._update(ctrl, current_force=0.0, dt=0.02, target_force=0.1)

        self.assertGreater(out, 0.13)

    def test_mid_positive_target_keeps_contact_seeking_floor(self):
        """Mid positive targets should not weaken precontact closure versus lower targets."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.low_force_target_threshold = 0.1
        ctrl.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for _ in range(8):
            out = self._update(ctrl, current_force=0.0, dt=0.02, target_force=0.2)

        self.assertGreater(out, 0.13)

    def test_mid_positive_target_remains_contact_seeking_under_noise(self):
        """Small precontact noise should not suppress closure for positive contact-seeking targets."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.low_force_target_threshold = 0.1
        ctrl.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for measured in (0.0, 0.03, 0.0, 0.04, 0.0, 0.02, 0.0, 0.03):
            out = self._update(ctrl, current_force=measured, dt=0.02, target_force=0.2)

        self.assertGreater(out, 0.13)

    def test_low_positive_target_stays_contact_seeking_under_noisy_near_contact_trace(self):
        """Low positive force targets should keep closing intent under noisy near-contact sensing."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.pre_contact_force_threshold = 0.05
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.low_force_target_threshold = 0.1
        ctrl.low_force_precontact_output_ratio = 0.18

        noisy_measurements = [0.0, 0.018, 0.0, 0.022, 0.0, 0.06, 0.0, 0.024, 0.0, 0.021]
        outputs = []
        for measured in noisy_measurements:
            outputs.append(self._update(ctrl, current_force=measured, dt=0.02, target_force=0.03))

        self.assertGreater(min(outputs), 0.01)
        self.assertGreater(outputs[-1], 0.025)

    def test_tiny_positive_target_does_not_slam_precontact_floor(self):
        """Tiny positive targets just above zero should ramp gently instead of hard-floor closing."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.low_force_target_threshold = 0.1
        ctrl.low_force_precontact_output_ratio = 0.18

        out = 0.0
        for _ in range(8):
            out = self._update(ctrl, current_force=0.0, dt=0.02, target_force=0.015)

        self.assertGreater(out, 0.0)
        self.assertLess(out, 0.06)

    # ------------------------------------------------------------------
    # Non-release tracking and release slew
    # ------------------------------------------------------------------

    def test_nonrelease_tracking_does_not_reverse_output(self):
        """Non-release targets should not produce reverse opening commands."""
        ctrl = self._make_controller(output_limit=0.8)
        ctrl.pre_contact_force_threshold = 0.0
        ctrl.last_output = -0.2

        out = self._update(ctrl, current_force=0.6, dt=0.02, target_force=0.2)
        self.assertGreaterEqual(out, 0.0)

    def test_release_phase_respects_contact_slew_limit(self):
        """Release in contact should use contact-scaled slew and keep bounded output."""
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5, soft_contact_enable=False)
        ctrl.release_target_threshold = -1e-6
        ctrl.release_contact_threshold = 0.10
        ctrl.release_contact_hysteresis = 0.02
        ctrl.release_contact_confirm_steps = 1
        ctrl.release_noise_force_floor = 0.0
        ctrl.release_contact_filter_alpha = 1.0
        ctrl.release_contact_velocity_scale = 0.2
        ctrl.last_output = 0.3

        dt = 0.02
        out = self._update(ctrl, current_force=0.3, dt=dt, target_force=-0.8)
        max_step = ctrl.max_velocity * dt * ctrl.release_contact_velocity_scale

        self.assertLessEqual(abs(out - 0.3), max_step + 1e-9)
        self.assertGreaterEqual(out, -ctrl.output_limit)
        self.assertLessEqual(out, ctrl.output_limit)

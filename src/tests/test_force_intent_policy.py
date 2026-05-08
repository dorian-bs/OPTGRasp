"""Regression and contract coverage for tests.test_force_intent_policy.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicy`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicyConfig`
    - `robot_grasp.robotics.control.force_intent.ForceControlPhase`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

from robot_grasp.robotics.control.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)


class TestForceIntentPolicyPhaseSelection(unittest.TestCase):
    """Phase selection contracts across release, pre-contact, and track regions."""

    def setUp(self):
        self.policy = ForceIntentPolicy(ForceIntentPolicyConfig())

    def test_release_phase_includes_zero_and_negative_targets(self):
        """Zero and negative targets should resolve to release phase."""
        cfg = self.policy.config

        self.assertEqual(self.policy.select_phase(0.0, 0.0), ForceControlPhase.RELEASE)
        self.assertEqual(self.policy.select_phase(0.2, -0.4), ForceControlPhase.RELEASE)
        self.assertEqual(
            self.policy.select_phase(0.2, cfg.zero_target_touch_threshold),
            ForceControlPhase.RELEASE,
        )

    def test_precontact_and_track_force_boundaries_are_explicit(self):
        """Pre-contact and tracking boundaries should remain deterministic."""
        cfg = self.policy.config
        target = cfg.zero_target_touch_threshold + 0.2

        precontact_force = cfg.pre_contact_force_threshold - 1e-6
        track_force = cfg.pre_contact_force_threshold

        self.assertEqual(self.policy.select_phase(precontact_force, target), ForceControlPhase.PRECONTACT)
        self.assertEqual(self.policy.select_phase(track_force, target), ForceControlPhase.TRACK)


class TestForceIntentPolicyReleaseShaping(unittest.TestCase):
    """Release shaping, debounce, and bounded slew contracts."""

    def setUp(self):
        self.policy = ForceIntentPolicy(ForceIntentPolicyConfig())

    def test_release_open_ratio_is_monotonic_for_stronger_negative_targets(self):
        """Stronger negative targets should not reduce opening ratio."""
        ratios = [
            self.policy.release_open_ratio(target)
            for target in (0.0, -0.02, -0.1, -0.5, -1.0, -2.0)
        ]

        for ratio in ratios:
            self.assertGreaterEqual(ratio, 0.0)
            self.assertLessEqual(ratio, 1.0)

        for prev, nxt in zip(ratios, ratios[1:]):
            self.assertGreaterEqual(nxt, prev - 1e-9)

    def test_release_contact_debounce_rejects_bursty_noise_and_exits_cleanly(self):
        """Intermittent spikes should not latch contact, and sustained low force should clear it."""
        cfg = self.policy.config
        cfg.release_contact_threshold = 0.10
        cfg.release_contact_hysteresis = 0.02
        cfg.release_contact_confirm_steps = 3
        cfg.release_noise_force_floor = 0.04
        cfg.release_contact_filter_alpha = 0.5

        state = None
        for measured in (0.0, 0.15, 0.0, 0.14, 0.0, 0.13, 0.0, 0.12, 0.0):
            state, _, in_contact = self.policy.update_release_contact_state(measured, state)
            self.assertFalse(in_contact)

        for _ in range(3):
            state, _, in_contact = self.policy.update_release_contact_state(0.4, state)
        self.assertTrue(in_contact)

        for _ in range(5):
            state, _, in_contact = self.policy.update_release_contact_state(0.0, state)
        self.assertFalse(in_contact)

    def test_release_command_respects_contact_slew_and_output_limits(self):
        """Release command should honor contact-aware slew scaling and output bounds."""
        cfg = self.policy.config
        cfg.release_contact_velocity_scale = 0.2

        dt = 0.02
        output_limit = 0.8
        max_velocity = 2.5
        last_output = 0.3

        _, contact_out, in_contact = self.policy.release_command(
            last_output=last_output,
            current_force=0.4,
            target_f0=-1.0,
            dt=dt,
            output_limit=output_limit,
            max_velocity=max_velocity,
            contact_override=True,
        )
        self.assertTrue(in_contact)

        max_contact_step = max_velocity * dt * cfg.release_contact_velocity_scale
        self.assertLessEqual(abs(contact_out - last_output), max_contact_step + 1e-9)
        self.assertGreaterEqual(contact_out, -output_limit)
        self.assertLessEqual(contact_out, output_limit)

        _, free_out, in_contact_free = self.policy.release_command(
            last_output=last_output,
            current_force=0.0,
            target_f0=-1.0,
            dt=dt,
            output_limit=output_limit,
            max_velocity=max_velocity,
            contact_override=False,
        )
        self.assertFalse(in_contact_free)
        self.assertLessEqual(abs(free_out - last_output), (max_velocity * dt) + 1e-9)
        self.assertGreaterEqual(abs(free_out - last_output), abs(contact_out - last_output) - 1e-9)


class TestForceIntentPolicyPrecontactShaping(unittest.TestCase):
    """Pre-contact shaping monotonicity and continuity contracts."""

    def setUp(self):
        cfg = ForceIntentPolicyConfig()
        cfg.zero_target_touch_threshold = 0.01
        cfg.low_force_target_threshold = 0.10
        cfg.low_force_precontact_output_ratio = 0.18
        self.policy = ForceIntentPolicy(cfg)

    def test_precontact_command_is_monotonic_with_increasing_target(self):
        """Higher positive targets should not weaken one-step pre-contact closure."""
        outputs = []
        for target in (0.011, 0.02, 0.05, 0.10, 0.20):
            _, new_output = self.policy.precontact_command(
                last_output=0.0,
                target_f0=target,
                dt=0.02,
                output_limit=0.8,
                max_velocity=100.0,
            )
            outputs.append(new_output)

        for prev, nxt in zip(outputs, outputs[1:]):
            self.assertGreaterEqual(nxt, prev - 1e-9)

    def test_precontact_target_ramp_has_no_discontinuous_jumps(self):
        """Pre-contact shaping should remain slew-bounded across low-force ramp transitions."""
        dt = 0.02
        output_limit = 0.8
        max_velocity = 2.5
        max_step = max_velocity * self.policy.config.pre_contact_velocity_scale * dt

        targets = (0.0101, 0.012, 0.018, 0.03, 0.05, 0.08, 0.10, 0.12)
        last_output = 0.0
        outputs = []

        for target in targets:
            _, new_output = self.policy.precontact_command(
                last_output=last_output,
                target_f0=target,
                dt=dt,
                output_limit=output_limit,
                max_velocity=max_velocity,
            )
            self.assertLessEqual(abs(new_output - last_output), max_step + 1e-9)
            self.assertGreaterEqual(new_output, 0.0)
            outputs.append(new_output)
            last_output = new_output

        for prev, nxt in zip(outputs, outputs[1:]):
            self.assertGreaterEqual(nxt, prev - 1e-9)


if __name__ == "__main__":
    unittest.main()

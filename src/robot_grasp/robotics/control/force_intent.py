"""Runtime module for robot_grasp.robotics.control.force_intent.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.robotics.control.defaults`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""


from dataclasses import dataclass
from enum import Enum

import numpy as np

from . import defaults as control_defaults


class ForceControlPhase(str, Enum):
    """High-level controller phase used by force-control policies."""

    PRECONTACT = "precontact"
    RELEASE = "release"
    TRACK = "track"


@dataclass
class ForceIntentPolicyConfig:
    """Configuration values for force-intent decisions and command shaping."""

    pre_contact_force_threshold: float = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD
    pre_contact_force_scale: float = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_SCALE
    pre_contact_velocity_scale: float = control_defaults.FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE

    release_target_threshold: float = control_defaults.FORCE_INTENT_RELEASE_TARGET_THRESHOLD
    release_contact_threshold: float = control_defaults.FORCE_INTENT_RELEASE_CONTACT_THRESHOLD
    release_contact_velocity_scale: float = control_defaults.FORCE_INTENT_RELEASE_CONTACT_VELOCITY_SCALE
    release_hold_nonnegative: bool = control_defaults.FORCE_INTENT_RELEASE_HOLD_NONNEGATIVE
    release_full_scale_force: float = control_defaults.FORCE_INTENT_RELEASE_FULL_SCALE_FORCE
    release_base_open: float = control_defaults.FORCE_INTENT_RELEASE_BASE_OPEN
    release_extra_open: float = control_defaults.FORCE_INTENT_RELEASE_EXTRA_OPEN
    release_curve_gain: float = control_defaults.FORCE_INTENT_RELEASE_CURVE_GAIN

    low_force_target_threshold: float = control_defaults.FORCE_INTENT_LOW_FORCE_TARGET_THRESHOLD
    low_force_velocity_scale: float = control_defaults.FORCE_INTENT_LOW_FORCE_VELOCITY_SCALE
    observer_windup_target_threshold: float = control_defaults.FORCE_INTENT_OBSERVER_WINDUP_TARGET_THRESHOLD
    observer_windup_force_threshold: float = control_defaults.FORCE_INTENT_OBSERVER_WINDUP_FORCE_THRESHOLD

    open_loop_force_tolerance: float = control_defaults.FORCE_INTENT_OPEN_LOOP_FORCE_TOLERANCE


class ForceIntentPolicy:
    """Policy helper that maps force targets/measurements to control intent."""

    def __init__(self, config: ForceIntentPolicyConfig | None = None):
        self.config = config if config is not None else ForceIntentPolicyConfig()

    def normalize_target_sequence(self, target_force, horizon: int):
        """Normalize scalar or vector target force input to a fixed horizon array."""

        horizon = int(max(1, horizon))
        if not isinstance(target_force, (list, tuple, np.ndarray)):
            return np.full(horizon, float(target_force), dtype=np.float64)

        target_force_seq = np.array(target_force, dtype=np.float64).flatten()
        if target_force_seq.size == 0:
            return np.zeros(horizon, dtype=np.float64)
        if target_force_seq.size < horizon:
            return np.pad(target_force_seq, (0, horizon - target_force_seq.size), "edge")
        return target_force_seq[:horizon]

    def select_phase(self, current_force: float, target_f0: float):
        """Select force-control phase from current measured force and target."""

        if float(target_f0) < float(self.config.release_target_threshold):
            return ForceControlPhase.RELEASE
        if float(current_force) < float(self.config.pre_contact_force_threshold):
            return ForceControlPhase.PRECONTACT
        return ForceControlPhase.TRACK

    def precontact_command(self, last_output: float, target_f0: float, dt: float, output_limit: float, max_velocity: float):
        """Compute bounded open-loop command increment for pre-contact motion."""

        force_scale = max(1e-6, float(self.config.pre_contact_force_scale))
        desired_cmd = float(np.tanh(float(target_f0) / force_scale)) * float(output_limit)
        max_du = (float(max_velocity) * float(self.config.pre_contact_velocity_scale)) * float(dt)
        command_du = float(np.clip(desired_cmd - float(last_output), -max_du, max_du))
        new_output = float(np.clip(float(last_output) + command_du, -float(output_limit), float(output_limit)))
        return command_du, new_output

    def release_open_ratio(self, target_f0: float):
        """Map negative release target magnitude to normalized opening ratio."""

        scale = max(1e-6, float(self.config.release_full_scale_force))
        norm = float(np.clip(abs(float(target_f0)) / scale, 0.0, 1.0))
        eased = float(1.0 - np.exp(-float(self.config.release_curve_gain) * norm))
        ratio = float(self.config.release_base_open) + (float(self.config.release_extra_open) * eased)
        return float(np.clip(ratio, 0.0, 1.0))

    def release_command(self, last_output: float, current_force: float, target_f0: float, dt: float, output_limit: float, max_velocity: float):
        """Compute release/open command with contact-aware velocity limiting."""

        desired_open = -float(output_limit) * self.release_open_ratio(target_f0)

        in_contact = max(0.0, float(current_force)) > float(self.config.release_contact_threshold)
        velocity_scale = float(np.clip(self.config.release_contact_velocity_scale, 0.0, 1.0)) if in_contact else 1.0
        max_du = float(max_velocity) * float(dt) * float(velocity_scale)

        desired_change = desired_open - float(last_output)
        command_du = float(np.clip(desired_change, -max_du, max_du))

        updated_output = float(last_output) + command_du
        if in_contact and bool(self.config.release_hold_nonnegative):
            updated_output = max(0.0, updated_output)

        new_output = float(np.clip(updated_output, -float(output_limit), float(output_limit)))
        return command_du, new_output, in_contact

    def low_force_velocity_limit(self, max_velocity: float, target_f0: float):
        """Return reduced velocity limit for near-zero force targets."""

        if float(target_f0) < float(self.config.low_force_target_threshold):
            return float(max_velocity) * float(self.config.low_force_velocity_scale)
        return float(max_velocity)

    def should_damp_observer(self, target_f0: float, current_force: float):
        """Return whether observer correction should be damped near open-loop regions."""

        return (
            float(target_f0) < float(self.config.observer_windup_target_threshold)
            or float(current_force) < float(self.config.observer_windup_force_threshold)
        )

    def open_loop_direct_command(
        self,
        last_output: float,
        ideal_force: float,
        target_f0: float,
        dt: float,
        output_limit: float,
        max_velocity: float,
    ):
        """Compute direct open-loop command toward target force with safety bounds."""

        if float(dt) <= 0.0:
            target = max(0.0, float(target_f0))
            measured = max(0.0, float(ideal_force))
            tol = max(0.0, float(self.config.open_loop_force_tolerance))
            if target <= tol:
                target_met = bool(measured <= tol)
            else:
                target_met = bool(measured >= target)
            return 0.0, float(last_output), target_met

        output_limit = max(1e-6, float(abs(output_limit)))
        measured = max(0.0, float(ideal_force))
        target = max(0.0, float(target_f0))
        tol = max(0.0, float(self.config.open_loop_force_tolerance))

        if target <= tol:
            target_met = bool(measured <= tol)
        else:
            target_met = bool(measured >= target)

        if target_met:
            desired_cmd = float(last_output)
        else:
            force_scale = max(1e-6, float(self.config.pre_contact_force_scale))
            ratio = float(np.clip(target / force_scale, 0.0, 1.0))
            desired_cmd = ratio * output_limit

        max_du = float(max(0.0, float(max_velocity)) * max(0.0, float(dt)))
        command_du = float(np.clip(desired_cmd - float(last_output), -max_du, max_du))

        updated_output = float(last_output) + command_du
        if target >= tol:
            updated_output = max(0.0, updated_output)

        new_output = float(np.clip(updated_output, -output_limit, output_limit))
        return command_du, new_output, target_met

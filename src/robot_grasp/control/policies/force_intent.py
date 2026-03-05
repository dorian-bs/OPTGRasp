from dataclasses import dataclass
from enum import Enum

import numpy as np


class ForceControlPhase(str, Enum):
    PRECONTACT = "precontact"
    RELEASE = "release"
    TRACK = "track"


@dataclass
class ForceIntentPolicyConfig:
    pre_contact_force_threshold: float = 0.05
    pre_contact_force_scale: float = 2.0
    pre_contact_velocity_scale: float = 1.0

    release_target_threshold: float = -1e-6
    release_contact_threshold: float = 0.10
    release_contact_velocity_scale: float = 0.35
    release_contact_hysteresis: float = 0.02
    release_transition_ramp_time: float = 0.15
    release_hold_nonnegative: bool = True
    release_full_scale_force: float = 2.0
    release_base_open: float = 0.20
    release_extra_open: float = 0.50
    release_curve_gain: float = 2.5

    low_force_target_threshold: float = 0.10
    low_force_velocity_scale: float = 0.25
    observer_windup_target_threshold: float = 0.10
    observer_windup_force_threshold: float = 0.10

    open_loop_force_tolerance: float = 0.05


class ForceIntentPolicy:
    def __init__(self, config: ForceIntentPolicyConfig | None = None):
        self.config = config if config is not None else ForceIntentPolicyConfig()
        self._release_in_contact = False
        self._release_transition_elapsed = max(0.0, float(self.config.release_transition_ramp_time))

    def normalize_target_sequence(self, target_force, horizon: int):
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
        if float(current_force) < float(self.config.pre_contact_force_threshold):
            return ForceControlPhase.PRECONTACT
        if float(target_f0) < float(self.config.release_target_threshold):
            return ForceControlPhase.RELEASE
        return ForceControlPhase.TRACK

    def precontact_command(self, last_output: float, target_f0: float, dt: float, output_limit: float, max_velocity: float):
        force_scale = max(1e-6, float(self.config.pre_contact_force_scale))
        desired_cmd = float(np.tanh(float(target_f0) / force_scale)) * float(output_limit)
        max_du = (float(max_velocity) * float(self.config.pre_contact_velocity_scale)) * float(dt)
        command_du = float(np.clip(desired_cmd - float(last_output), -max_du, max_du))
        new_output = float(np.clip(float(last_output) + command_du, -float(output_limit), float(output_limit)))
        return command_du, new_output

    def release_open_ratio(self, target_f0: float):
        scale = max(1e-6, float(self.config.release_full_scale_force))
        norm = float(np.clip(abs(float(target_f0)) / scale, 0.0, 1.0))
        eased = float(1.0 - np.exp(-float(self.config.release_curve_gain) * norm))
        ratio = float(self.config.release_base_open) + (float(self.config.release_extra_open) * eased)
        return float(np.clip(ratio, 0.0, 1.0))

    def _release_contact_and_velocity_scale(self, current_force: float, dt: float):
        threshold = float(self.config.release_contact_threshold)
        hysteresis = max(0.0, float(self.config.release_contact_hysteresis))
        on_threshold = threshold + 0.5 * hysteresis
        off_threshold = max(0.0, threshold - 0.5 * hysteresis)

        force_val = max(0.0, float(current_force))
        was_in_contact = self._release_in_contact

        if was_in_contact:
            self._release_in_contact = force_val > off_threshold
        else:
            self._release_in_contact = force_val > on_threshold

        ramp_time = max(0.0, float(self.config.release_transition_ramp_time))
        if self._release_in_contact:
            self._release_transition_elapsed = 0.0
        else:
            if was_in_contact:
                self._release_transition_elapsed = 0.0
            else:
                self._release_transition_elapsed = min(
                    ramp_time,
                    self._release_transition_elapsed + max(0.0, float(dt)),
                )

        contact_scale = float(np.clip(self.config.release_contact_velocity_scale, 0.0, 1.0))
        if self._release_in_contact:
            velocity_scale = contact_scale
        elif ramp_time <= 1e-6:
            velocity_scale = 1.0
        else:
            alpha = float(np.clip(self._release_transition_elapsed / ramp_time, 0.0, 1.0))
            velocity_scale = contact_scale + (1.0 - contact_scale) * alpha

        return self._release_in_contact, float(np.clip(velocity_scale, 0.0, 1.0))

    def release_command(self, last_output: float, current_force: float, target_f0: float, dt: float, output_limit: float, max_velocity: float):
        desired_open = -float(output_limit) * self.release_open_ratio(target_f0)

        in_contact, velocity_scale = self._release_contact_and_velocity_scale(current_force, dt)
        max_du = float(max_velocity) * float(dt) * float(velocity_scale)

        desired_change = desired_open - float(last_output)
        command_du = float(np.clip(desired_change, -max_du, max_du))

        updated_output = float(last_output) + command_du
        if in_contact and bool(self.config.release_hold_nonnegative):
            updated_output = max(0.0, updated_output)

        new_output = float(np.clip(updated_output, -float(output_limit), float(output_limit)))
        return command_du, new_output, in_contact

    def low_force_velocity_limit(self, max_velocity: float, target_f0: float):
        if float(target_f0) < float(self.config.low_force_target_threshold):
            return float(max_velocity) * float(self.config.low_force_velocity_scale)
        return float(max_velocity)

    def should_damp_observer(self, target_f0: float, current_force: float):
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

        force_error = float(target - measured)
        if target <= tol:
            target_met = bool(measured <= tol)
        else:
            target_met = bool(measured >= target)

        if target_met:
            desired_cmd = float(last_output)
        else:
            force_scale = max(1e-6, float(self.config.pre_contact_force_scale))
            correction = (force_error / force_scale) * output_limit
            desired_cmd = float(last_output) + float(correction)

        command_du = float(desired_cmd - float(last_output))

        updated_output = float(desired_cmd)
        if target >= tol:
            updated_output = max(0.0, updated_output)

        new_output = float(np.clip(updated_output, -output_limit, output_limit))
        return command_du, new_output, target_met

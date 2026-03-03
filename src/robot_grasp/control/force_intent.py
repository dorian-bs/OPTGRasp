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
    release_hold_nonnegative: bool = True
    release_full_scale_force: float = 2.0
    release_base_open: float = 0.20
    release_extra_open: float = 0.50
    release_curve_gain: float = 2.5

    low_force_target_threshold: float = 0.10
    low_force_velocity_scale: float = 0.25
    observer_windup_target_threshold: float = 0.10
    observer_windup_force_threshold: float = 0.10


class ForceIntentPolicy:
    def __init__(self, config: ForceIntentPolicyConfig | None = None):
        self.config = config if config is not None else ForceIntentPolicyConfig()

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

    def release_command(self, last_output: float, current_force: float, target_f0: float, dt: float, output_limit: float, max_velocity: float):
        desired_open = -float(output_limit) * self.release_open_ratio(target_f0)

        in_contact = float(current_force) > float(self.config.release_contact_threshold)
        max_du = float(max_velocity) * float(dt)
        if in_contact:
            max_du *= float(self.config.release_contact_velocity_scale)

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

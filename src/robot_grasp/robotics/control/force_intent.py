"""Force-intent policy: phase selection, command shaping, and release-contact gating.

Role in runtime architecture:
    Provide phase-aware open-loop and bounded command logic consumed by both PID
    and MPC controllers.  Centralizes pre-contact ramp, release-open, and
    tracking-bound decisions so controller implementations stay thin.
Key collaborators:
    - ``robot_grasp.robotics.control.defaults`` (canonical force-intent constants)
    - ``robot_grasp.robotics.control.base.ControllerBase`` (syncs config each tick)
Invariants and safety constraints:
    - Phase transitions are deterministic for identical force/target sequences.
    - Release contact gating uses hysteresis and debounce to avoid noise-driven chatter.
    - All command outputs are clamped to ``output_limit`` before returning.
"""


from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any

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
    zero_target_touch_threshold: float = control_defaults.FORCE_INTENT_ZERO_TARGET_TOUCH_THRESHOLD
    zero_target_release_open_ratio: float = control_defaults.FORCE_INTENT_ZERO_TARGET_RELEASE_OPEN_RATIO

    release_target_threshold: float = control_defaults.FORCE_INTENT_RELEASE_TARGET_THRESHOLD
    release_contact_threshold: float = control_defaults.FORCE_INTENT_RELEASE_CONTACT_THRESHOLD
    release_contact_hysteresis: float = control_defaults.FORCE_INTENT_RELEASE_CONTACT_HYSTERESIS
    release_contact_confirm_steps: int = control_defaults.FORCE_INTENT_RELEASE_CONTACT_CONFIRM_STEPS
    release_noise_force_floor: float = control_defaults.FORCE_INTENT_RELEASE_NOISE_FORCE_FLOOR
    release_contact_filter_alpha: float = control_defaults.FORCE_INTENT_RELEASE_CONTACT_FILTER_ALPHA
    release_contact_velocity_scale: float = control_defaults.FORCE_INTENT_RELEASE_CONTACT_VELOCITY_SCALE
    release_hold_nonnegative: bool = control_defaults.FORCE_INTENT_RELEASE_HOLD_NONNEGATIVE
    release_full_scale_force: float = control_defaults.FORCE_INTENT_RELEASE_FULL_SCALE_FORCE
    release_base_open: float = control_defaults.FORCE_INTENT_RELEASE_BASE_OPEN
    release_extra_open: float = control_defaults.FORCE_INTENT_RELEASE_EXTRA_OPEN
    release_curve_gain: float = control_defaults.FORCE_INTENT_RELEASE_CURVE_GAIN

    low_force_target_threshold: float = control_defaults.FORCE_INTENT_LOW_FORCE_TARGET_THRESHOLD
    low_force_precontact_output_ratio: float = control_defaults.FORCE_INTENT_LOW_FORCE_PRECONTACT_OUTPUT_RATIO
    low_force_velocity_scale: float = control_defaults.FORCE_INTENT_LOW_FORCE_VELOCITY_SCALE
    observer_windup_target_threshold: float = control_defaults.FORCE_INTENT_OBSERVER_WINDUP_TARGET_THRESHOLD
    observer_windup_force_threshold: float = control_defaults.FORCE_INTENT_OBSERVER_WINDUP_FORCE_THRESHOLD

    open_loop_force_tolerance: float = control_defaults.FORCE_INTENT_OPEN_LOOP_FORCE_TOLERANCE


@dataclass
class ReleaseContactState:
    """Debounced release-contact state shared across controller implementations."""

    filtered_force: float = 0.0
    in_contact: bool = False
    contact_steps: int = 0
    nocontact_steps: int = 0


# Canonical field order used when syncing runtime-tunable intent parameters.
FORCE_INTENT_CONFIG_FIELDS = tuple(ForceIntentPolicyConfig.__dataclass_fields__.keys())


class ForceIntentPolicy:
    """Policy helper that maps force targets/measurements to control intent."""

    def __init__(self, config: ForceIntentPolicyConfig | None = None):
        self.config = config if config is not None else ForceIntentPolicyConfig()
        self._last_source_hash: int | None = None

    @staticmethod
    def _coerce_config_value(template: bool | int | float, value: Any) -> bool | int | float:
        """Coerce runtime-assigned values to match config field type semantics."""

        if isinstance(template, bool):
            if isinstance(value, str):
                token = value.strip().lower()
                if token in {"1", "true", "yes", "on"}:
                    return True
                if token in {"0", "false", "no", "off", ""}:
                    return False
                return bool(template)
            return bool(value)
        if isinstance(template, int) and not isinstance(template, bool):
            try:
                return int(value)
            except (TypeError, ValueError):
                return int(template)
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(template)

    @staticmethod
    def _coerce_release_contact_state(state: ReleaseContactState | None) -> ReleaseContactState:
        """Normalize release-contact state payload to canonical scalar types."""

        if state is None:
            return ReleaseContactState()
        return ReleaseContactState(
            filtered_force=float(getattr(state, "filtered_force", 0.0)),
            in_contact=bool(getattr(state, "in_contact", False)),
            contact_steps=max(0, int(getattr(state, "contact_steps", 0))),
            nocontact_steps=max(0, int(getattr(state, "nocontact_steps", 0))),
        )

    def sync_from_source(self, source: object, fields: tuple[str, ...] | None = None) -> None:
        """Canonical source-to-policy synchronization entrypoint for controllers."""

        self.sync_config_from(source, fields=fields)

    def sync_config_from(self, source: object, fields: tuple[str, ...] | None = None) -> None:
        """Copy runtime intent parameters from a controller-like source object.

        Uses a hash-based dirty flag to skip redundant syncs when source
        values have not changed — this function is called every physics step
        but field values change only on user interaction or scenario switch.
        """

        cfg = self.config
        field_names = FORCE_INTENT_CONFIG_FIELDS if fields is None else tuple(fields)

        # Build a lightweight hash of source field values.
        source_values = []
        for field in field_names:
            if hasattr(source, field):
                source_values.append((field, getattr(source, field)))
        source_hash = hash(tuple(source_values))
        if source_hash == self._last_source_hash:
            return
        self._last_source_hash = source_hash

        for field, value in source_values:
            current = getattr(cfg, field)
            setattr(cfg, field, self._coerce_config_value(current, value))

    def apply_open_loop_bookkeeping(self, controller: Any, target_f0: float, current_force: float, command_du: float, new_output: float) -> float:
        """Apply controller-agnostic bookkeeping for pre-contact or release open-loop phases."""

        controller.last_error = float(target_f0 - current_force)
        controller.last_p = float(command_du)
        controller.last_d = 0.0
        controller.last_output = float(new_output)
        return float(controller.last_output)

    def update_release_contact_state(self, current_force: float, state: ReleaseContactState | None) -> tuple[ReleaseContactState, float, bool]:
        """Filter, hysteresis-gate, and debounce release contact state under noisy force input."""

        state = self._coerce_release_contact_state(state)

        noise_floor = max(0.0, float(self.config.release_noise_force_floor))
        measured = max(0.0, float(current_force) - noise_floor)
        alpha = float(max(0.0, min(1.0, self.config.release_contact_filter_alpha)))
        state.filtered_force = (alpha * measured) + ((1.0 - alpha) * float(state.filtered_force))

        threshold = max(0.0, float(self.config.release_contact_threshold))
        hysteresis = max(0.0, float(self.config.release_contact_hysteresis))
        enter_thr = threshold + hysteresis
        exit_thr = max(0.0, threshold - hysteresis)
        confirm_steps = max(1, int(self.config.release_contact_confirm_steps))

        if state.in_contact:
            if float(state.filtered_force) <= exit_thr:
                state.nocontact_steps += 1
            else:
                state.nocontact_steps = 0
            state.contact_steps = 0
            if state.nocontact_steps >= confirm_steps:
                state.in_contact = False
                state.nocontact_steps = 0
        else:
            if float(state.filtered_force) >= enter_thr:
                state.contact_steps += 1
            else:
                state.contact_steps = 0
            state.nocontact_steps = 0
            if state.contact_steps >= confirm_steps:
                state.in_contact = True
                state.contact_steps = 0

        return state, float(state.filtered_force), bool(state.in_contact)

    def normalize_target_sequence(self, target_force: float | list[float] | np.ndarray, horizon: int) -> np.ndarray:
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

    def is_release_target(self, target_f0: float) -> bool:
        """Return whether target force belongs to release/open phase."""

        target = float(target_f0)
        if target < float(self.config.release_target_threshold):
            return True
        return target <= float(self.config.zero_target_touch_threshold)

    def select_phase(self, current_force: float, target_f0: float) -> ForceControlPhase:
        """Select force-control phase from current measured force and target."""

        if self.is_release_target(target_f0):
            return ForceControlPhase.RELEASE
        if float(current_force) < float(self.config.pre_contact_force_threshold):
            return ForceControlPhase.PRECONTACT
        return ForceControlPhase.TRACK

    def precontact_command(self, last_output: float, target_f0: float, dt: float, output_limit: float, max_velocity: float) -> tuple[float, float]:
        """Compute bounded open-loop command increment for pre-contact motion."""

        target = float(target_f0)
        force_scale = max(1e-6, float(self.config.pre_contact_force_scale))
        desired_cmd = float(np.tanh(target / force_scale)) * float(output_limit)

        near_zero_threshold = float(self.config.zero_target_touch_threshold)
        low_force_threshold = float(self.config.low_force_target_threshold)
        if target > near_zero_threshold:
            if low_force_threshold <= near_zero_threshold:
                # Keep misconfigured thresholds deterministic: once target leaves
                # the zero-touch band, use full low-force close-floor support.
                ramp = 1.0
            else:
                span = low_force_threshold - near_zero_threshold
                ramp = float(max(0.0, min(1.0, (target - near_zero_threshold) / span)))
            min_ratio = float(max(0.0, min(1.0, self.config.low_force_precontact_output_ratio))) * ramp
            # Keep the low-force close floor continuous above threshold to avoid
            # larger positive targets producing weaker pre-contact closure.
            desired_cmd = max(desired_cmd, float(output_limit) * min_ratio)

        max_du = (float(max_velocity) * float(self.config.pre_contact_velocity_scale)) * float(dt)
        command_du = float(max(-max_du, min(max_du, desired_cmd - float(last_output))))
        new_output = float(max(-float(output_limit), min(float(output_limit), float(last_output) + command_du)))
        return command_du, new_output

    def enforce_tracking_output_bounds(self, output: float, target_f0: float) -> float:
        """Apply deterministic post-tracking safety bounds for non-release targets."""

        bounded = float(output)
        if float(target_f0) >= float(self.config.release_target_threshold):
            bounded = max(0.0, bounded)
        return float(bounded)

    def release_open_ratio(self, target_f0: float) -> float:
        """Map negative release target magnitude to normalized opening ratio."""

        target = float(target_f0)
        near_zero_release = float(self.config.release_target_threshold) <= target <= float(self.config.zero_target_touch_threshold)
        if near_zero_release:
            return float(max(0.0, min(1.0, self.config.zero_target_release_open_ratio)))

        scale = max(1e-6, float(self.config.release_full_scale_force))
        norm = float(max(0.0, min(1.0, abs(target) / scale)))
        eased = float(1.0 - math.exp(-float(self.config.release_curve_gain) * norm))
        ratio = float(self.config.release_base_open) + (float(self.config.release_extra_open) * eased)
        return float(max(0.0, min(1.0, ratio)))

    def release_command(
        self,
        last_output: float,
        current_force: float,
        target_f0: float,
        dt: float,
        output_limit: float,
        max_velocity: float,
        *,
        contact_override: bool | None = None,
    ) -> tuple[float, float, bool]:
        """Compute release/open command with contact-aware velocity limiting."""

        desired_open = -float(output_limit) * self.release_open_ratio(target_f0)

        if contact_override is None:
            in_contact = max(0.0, float(current_force)) > float(self.config.release_contact_threshold)
        else:
            in_contact = bool(contact_override)
        velocity_scale = float(max(0.0, min(1.0, self.config.release_contact_velocity_scale))) if in_contact else 1.0
        max_du = float(max_velocity) * float(dt) * float(velocity_scale)

        desired_change = desired_open - float(last_output)
        command_du = float(max(-max_du, min(max_du, desired_change)))

        updated_output = float(last_output) + command_du
        # Keep hold-nonnegative semantics only for explicit negative release targets.
        if in_contact and bool(self.config.release_hold_nonnegative) and float(target_f0) < float(self.config.release_target_threshold):
            updated_output = max(0.0, updated_output)

        new_output = float(max(-float(output_limit), min(float(output_limit), updated_output)))
        return command_du, new_output, in_contact

    def open_loop_direct_command(
        self,
        last_output: float,
        ideal_force: float,
        target_f0: float,
        dt: float,
        output_limit: float,
        max_velocity: float,
    ) -> tuple[float, float, bool]:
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
            ratio = float(max(0.0, min(1.0, target / force_scale)))
            desired_cmd = ratio * output_limit

        max_du = float(max(0.0, float(max_velocity)) * max(0.0, float(dt)))
        command_du = float(max(-max_du, min(max_du, desired_cmd - float(last_output))))

        updated_output = float(last_output) + command_du
        if target >= tol:
            updated_output = max(0.0, updated_output)

        new_output = float(max(-output_limit, min(output_limit, updated_output)))
        return command_du, new_output, target_met

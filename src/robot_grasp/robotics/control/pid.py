"""Runtime module for robot_grasp.robotics.control.pid.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.robotics.control.force_intent.ForceControlPhase`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicy`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicyConfig`
    - `robot_grasp.robotics.control.defaults`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""


from __future__ import annotations

import logging
from typing import Union

import numpy as np

from robot_grasp.robotics.control.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)
from . import defaults as control_defaults

logger = logging.getLogger(__name__)


class PIDController:
    """Phase-aware PID force controller with bounded output and slew limits."""

    _INTENT_SYNC_FIELDS = (
        "pre_contact_force_threshold",
        "pre_contact_force_scale",
        "pre_contact_velocity_scale",
        "release_target_threshold",
        "release_contact_threshold",
        "release_contact_velocity_scale",
        "release_hold_nonnegative",
        "release_full_scale_force",
        "release_base_open",
        "release_extra_open",
        "release_curve_gain",
    )

    def __init__(
        self,
        kp: float,
        ki: float,
        kd: float,
        setpoint: float,
        output_limit: float = control_defaults.DEFAULT_CONTROLLER_OUTPUT_LIMIT,
        max_velocity: float = control_defaults.DEFAULT_MAX_VEL,
        integral_output_limit: float | None = None,
    ) -> None:
        """Initialize controller gains, limits, and force-intent policy hooks."""

        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.setpoint = setpoint

        self.output_limit = output_limit
        self.max_velocity = max_velocity
        self.integral_output_limit = (
            output_limit if integral_output_limit is None else abs(float(integral_output_limit))
        )

        self.integral = 0.0
        self.prev_error = 0.0

        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_error = 0.0
        self.last_output = 0.0

        self.filtered_measurement = 0.0
        self.measurement_alpha = 0.25
        self.derivative_alpha = 0.2

        self.pre_contact_force_threshold = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD
        self.pre_contact_force_scale = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_SCALE
        self.pre_contact_velocity_scale = control_defaults.FORCE_INTENT_PRE_CONTACT_VELOCITY_SCALE

        self.release_target_threshold = control_defaults.FORCE_INTENT_RELEASE_TARGET_THRESHOLD
        self.release_contact_threshold = control_defaults.FORCE_INTENT_RELEASE_CONTACT_THRESHOLD
        self.release_contact_velocity_scale = control_defaults.FORCE_INTENT_RELEASE_CONTACT_VELOCITY_SCALE
        self.release_hold_nonnegative = control_defaults.FORCE_INTENT_RELEASE_HOLD_NONNEGATIVE
        self.release_full_scale_force = control_defaults.FORCE_INTENT_RELEASE_FULL_SCALE_FORCE
        self.release_base_open = control_defaults.FORCE_INTENT_RELEASE_BASE_OPEN
        self.release_extra_open = control_defaults.FORCE_INTENT_RELEASE_EXTRA_OPEN
        self.release_curve_gain = control_defaults.FORCE_INTENT_RELEASE_CURVE_GAIN

        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())

    def _sync_intent_policy(self):
        """Propagate runtime-tunable release/pre-contact fields to intent policy."""

        cfg = self.intent_policy.config
        for field in self._INTENT_SYNC_FIELDS:
            value = getattr(self, field)
            current = getattr(cfg, field)
            if isinstance(current, bool):
                setattr(cfg, field, bool(value))
            else:
                setattr(cfg, field, float(value))

    def _apply_open_loop_phase(self, target_f0: float, current_force: float, command_du: float, new_output: float) -> float:
        self.integral *= 0.5
        self.prev_error = 0.0
        self.last_error = float(target_f0 - current_force)
        self.last_p = float(command_du)
        self.last_i = float(self.ki * self.integral)
        self.last_d = 0.0
        self.last_output = float(new_output)
        return self.last_output

    def update(self, measurement: float, dt: float, target_force: Union[float, list, np.ndarray, None] = None) -> float:
        """Update PID state and return new bounded command output."""

        if dt <= 0.0:
            return self.last_output

        if target_force is not None:
            if isinstance(target_force, (list, np.ndarray)):
                self.setpoint = target_force[0]
            else:
                self.setpoint = target_force

        self._sync_intent_policy()
        target_f0 = float(self.setpoint)
        current_force = max(0.0, float(measurement))
        phase = self.intent_policy.select_phase(current_force, target_f0)
        if phase == ForceControlPhase.RELEASE:
            command_du, new_output, _ = self.intent_policy.release_command(
                last_output=self.last_output,
                current_force=current_force,
                target_f0=target_f0,
                dt=dt,
                output_limit=self.output_limit,
                max_velocity=self.max_velocity,
            )
            return self._apply_open_loop_phase(target_f0, current_force, command_du, new_output)

        if phase == ForceControlPhase.PRECONTACT:
            command_du, new_output = self.intent_policy.precontact_command(
                last_output=self.last_output,
                target_f0=target_f0,
                dt=dt,
                output_limit=self.output_limit,
                max_velocity=self.max_velocity,
            )
            return self._apply_open_loop_phase(target_f0, current_force, command_du, new_output)

        meas = float(current_force)
        self.filtered_measurement = (
            self.measurement_alpha * meas
            + (1.0 - self.measurement_alpha) * self.filtered_measurement
        )

        error = target_f0 - self.filtered_measurement
        p = self.kp * error

        self.integral += error * dt
        self.integral = max(0.0, float(self.integral))
        i = self.ki * self.integral
        i = float(np.clip(i, -self.integral_output_limit, self.integral_output_limit))

        if abs(self.ki) > 1e-12:
            self.integral = max(0.0, float(i / self.ki))

        raw_d = (error - self.prev_error) / dt
        prev_d = self.last_d / self.kd if abs(self.kd) > 1e-12 else 0.0
        alpha = float(np.clip(self.derivative_alpha, 0.0, 1.0))
        filtered_d = (alpha * raw_d) + ((1.0 - alpha) * prev_d)

        d = self.kd * filtered_d
        self.prev_error = error

        desired_output = p + i + d

        max_change = self.max_velocity * dt
        desired_change = desired_output - self.last_output

        actual_change = np.clip(desired_change, -max_change, max_change)
        output = self.last_output + actual_change

        output = np.clip(output, -self.output_limit, self.output_limit)

        self.last_p = p
        self.last_i = i
        self.last_d = d
        self.last_error = error
        self.last_output = output

        return self.last_output

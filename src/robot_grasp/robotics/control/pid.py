"""PID feedback controller for force control."""

from __future__ import annotations

import logging
from typing import Union

import numpy as np

from robot_grasp.robotics.control.force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)

logger = logging.getLogger(__name__)


class PIDController:
    """Contact-aware PID force controller with bounded output and slew limits."""

    def __init__(
        self,
        kp: float,
        ki: float,
        kd: float,
        setpoint: float,
        output_limit: float = 0.5,
        max_velocity: float = 2.0,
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
        self.filtered_setpoint = setpoint
        self.contact_state = False

        self.contact_on_threshold = 0.08
        self.contact_off_threshold = 0.04
        self.measurement_alpha = 0.25
        self.contact_kp_scale = 0.35
        self.contact_velocity_scale = 0.35
        self.contact_setpoint_rate = 4.0
        self.contact_error_deadband = 0.03

        self.pre_contact_force_threshold = 0.05
        self.pre_contact_force_scale = 2.0
        self.pre_contact_velocity_scale = 1.0

        self.release_target_threshold = -1e-6
        self.release_contact_threshold = 0.10
        self.release_contact_velocity_scale = 0.35
        self.release_hold_nonnegative = True
        self.release_full_scale_force = 2.0
        self.release_base_open = 0.20
        self.release_extra_open = 0.50
        self.release_curve_gain = 2.5

        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())

    def _sync_intent_policy(self):
        """Propagate runtime-tunable release/pre-contact fields to intent policy."""

        cfg = self.intent_policy.config
        cfg.pre_contact_force_threshold = float(self.pre_contact_force_threshold)
        cfg.pre_contact_force_scale = float(self.pre_contact_force_scale)
        cfg.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)

        cfg.release_target_threshold = float(self.release_target_threshold)
        cfg.release_contact_threshold = float(self.release_contact_threshold)
        cfg.release_contact_velocity_scale = float(self.release_contact_velocity_scale)
        cfg.release_hold_nonnegative = bool(self.release_hold_nonnegative)
        cfg.release_full_scale_force = float(self.release_full_scale_force)
        cfg.release_base_open = float(self.release_base_open)
        cfg.release_extra_open = float(self.release_extra_open)
        cfg.release_curve_gain = float(self.release_curve_gain)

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
        release_threshold = float(self.release_target_threshold)
        if phase == ForceControlPhase.RELEASE or (
            phase == ForceControlPhase.PRECONTACT and target_f0 < release_threshold
        ):
            if phase == ForceControlPhase.RELEASE:
                command_du, new_output, _ = self.intent_policy.release_command(
                    last_output=self.last_output,
                    current_force=current_force,
                    target_f0=target_f0,
                    dt=dt,
                    output_limit=self.output_limit,
                    max_velocity=self.max_velocity,
                )
            else:
                command_du, new_output = self.intent_policy.precontact_command(
                    last_output=self.last_output,
                    target_f0=target_f0,
                    dt=dt,
                    output_limit=self.output_limit,
                    max_velocity=self.max_velocity,
                )

            self.integral *= 0.5
            self.prev_error = 0.0
            self.last_error = float(target_f0 - current_force)
            self.last_p = float(command_du)
            self.last_i = float(self.ki * self.integral)
            self.last_d = 0.0
            self.last_output = float(new_output)
            return self.last_output

        meas = float(measurement)
        self.filtered_measurement = (
            self.measurement_alpha * meas
            + (1.0 - self.measurement_alpha) * self.filtered_measurement
        )

        if self.contact_state:
            if self.filtered_measurement < self.contact_off_threshold:
                self.contact_state = False
        else:
            if self.filtered_measurement > self.contact_on_threshold:
                self.contact_state = True

        desired_setpoint = float(self.setpoint)
        if self.contact_state:
            max_sp_step = self.contact_setpoint_rate * dt
            sp_delta = desired_setpoint - self.filtered_setpoint
            sp_delta = float(np.clip(sp_delta, -max_sp_step, max_sp_step))
            self.filtered_setpoint = self.filtered_setpoint + sp_delta
        else:
            self.filtered_setpoint = desired_setpoint

        error = self.filtered_setpoint - self.filtered_measurement
        if self.contact_state and abs(error) < self.contact_error_deadband:
            error = 0.0

        kp_eff = self.kp * (self.contact_kp_scale if self.contact_state else 1.0)

        p = kp_eff * error

        self.integral += error * dt
        self.integral = max(0.0, float(self.integral))
        i = self.ki * self.integral
        i = float(np.clip(i, -self.integral_output_limit, self.integral_output_limit))

        if abs(self.ki) > 1e-12:
            self.integral = max(0.0, float(i / self.ki))

        raw_d = (error - self.prev_error) / dt
        alpha = 0.5
        filtered_d = alpha * raw_d + (1 - alpha) * (self.last_d / self.kd if self.kd > 0 else 0)

        d = self.kd * filtered_d
        self.prev_error = error

        desired_output = p + i + d

        velocity_scale = self.contact_velocity_scale if self.contact_state else 1.0
        max_change = (self.max_velocity * velocity_scale) * dt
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

"""Analytical pneumatic sensor with multi-channel aggregation (N1 family).

Role in runtime architecture:
    Map compression depth to a polynomial voltage signal mimicking a sealed
    pneumatic / capacitive transducer, with multi-channel aggregation rules.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.defaults`` (DEFAULT_ANALYTICAL_* parameters)
    - ``docs/reference/n1-equation-sheet.md``
Invariants and safety constraints:
    - Voltage clipping respects ``min_voltage_v`` / ``max_voltage_v`` when
      ``saturate_limits`` is True.
    - ``infer_force`` selects the smallest non-negative quadratic root for
      physical plausibility.
"""


from __future__ import annotations

import math
from typing import Any, Mapping

import logging

import numpy as np

from robot_grasp.config.runtime_logging import log_event
from .. import defaults as sensor_defaults
from ._base import BaseSensor, _float_force


__all__ = ["AnalyticalPneumaticSensor"]


logger = logging.getLogger(__name__)


class AnalyticalPneumaticSensor(BaseSensor):
    """Analytical pneumatic sensor with multi-channel aggregation (N1 family).

    Voltage model (per channel):
        V = c0 + c1 * d + c2 * d^2
    where d is compression depth (meters).

    Multi-channel aggregation (see docs/reference/n1-equation-sheet.md):
        1 channel:  direct pass-through.
        2 channels: adaptive blend between mean and max using spread-based weight.
        3+ channels: 0.65 * Q25 + 0.35 * mean (robust to outliers).
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        stiffness_n_per_m: float = sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
        voltage_bias_v: float = sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V,
        voltage_gain_v_per_m: float = sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M,
        voltage_quadratic_v_per_m2: float = sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2,
        min_voltage_v: float | None = sensor_defaults.DEFAULT_ANALYTICAL_MIN_VOLTAGE_V,
        max_voltage_v: float | None = sensor_defaults.DEFAULT_ANALYTICAL_MAX_VOLTAGE_V,
        force_deadzone_n: float = sensor_defaults.DEFAULT_ANALYTICAL_FORCE_DEADZONE_N,
        depth_force_consistency_ratio: float = sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO,
        depth_force_blend: float = sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND,
        depth_dynamics_tau_s: float = sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.stiffness_n_per_m = max(1e-6, float(stiffness_n_per_m))
        self.c0 = float(voltage_bias_v)
        self.c1 = float(voltage_gain_v_per_m)
        self.c2 = float(voltage_quadratic_v_per_m2)
        self.vmin = None if min_voltage_v is None else float(min_voltage_v)
        self.vmax = None if max_voltage_v is None else float(max_voltage_v)
        self.force_deadzone_n = max(0.0, float(force_deadzone_n))
        self.depth_force_consistency_ratio = max(0.0, float(depth_force_consistency_ratio))
        self.depth_force_blend = min(max(float(depth_force_blend), 0.0), 1.0)
        self.depth_dynamics_tau_s = max(0.0, float(depth_dynamics_tau_s))
        self._last_voltage = 0.0
        self._last_depth_m = 0.0
        self._warned_missing_dt = False

    def _clip_voltage(self, voltage_v: float) -> float:
        if not self.saturate_limits:
            return float(voltage_v)
        voltage = float(voltage_v)
        if self.vmin is not None:
            voltage = max(self.vmin, voltage)
        if self.vmax is not None:
            voltage = min(self.vmax, voltage)
        return float(voltage)

    @staticmethod
    def _coerce_depth_from_context(context: Mapping[str, Any] | None, fallback_depth_m: float) -> float:
        if not isinstance(context, Mapping):
            return max(0.0, float(fallback_depth_m))
        try:
            depth = float(context.get("compression_depth_m", fallback_depth_m))
        except (TypeError, ValueError):
            depth = float(fallback_depth_m)
        return max(0.0, depth)

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Read ideal force and compute pneumatic sensor voltage response."""
        force_n = max(0.0, _float_force(ideal_force))
        force_depth_m = force_n / self.stiffness_n_per_m
        context_depth_m = self._coerce_depth_from_context(context, force_depth_m)

        if force_depth_m <= 0.0:
            target_depth_m = 0.0
        else:
            if self.depth_force_consistency_ratio > 0.0:
                depth_cap = force_depth_m * self.depth_force_consistency_ratio
                bounded_context_depth_m = min(context_depth_m, float(depth_cap))
            else:
                bounded_context_depth_m = context_depth_m

            target_depth_m = (
                (self.depth_force_blend * force_depth_m)
                + ((1.0 - self.depth_force_blend) * bounded_context_depth_m)
            )

        dt_s = None
        try:
            if dt is not None:
                dt_s = max(0.0, float(dt))
        except (TypeError, ValueError):
            dt_s = None

        if self.depth_dynamics_tau_s > 0.0 and dt_s is not None and dt_s > 0.0:
            alpha = 1.0 - math.exp(-dt_s / self.depth_dynamics_tau_s)
            depth_m = ((1.0 - alpha) * self._last_depth_m) + (alpha * target_depth_m)
        else:
            if (
                self.depth_dynamics_tau_s > 0.0
                and not self._warned_missing_dt
            ):
                # First-order depth dynamics requested but caller did not
                # provide a positive ``dt`` — the low-pass filter is silently
                # disabled. Warn once so callers can wire ``dt`` through.
                log_event(
                    logger,
                    logging.WARNING,
                    "n1.dt_missing_dynamics_disabled",
                    "tau_s=%.4g configured but dt unavailable; depth dynamics disabled"
                    % self.depth_dynamics_tau_s,
                )
                self._warned_missing_dt = True
            depth_m = target_depth_m

        depth_m = max(0.0, float(depth_m))
        self._last_depth_m = depth_m

        voltage = self.c0 + (self.c1 * depth_m) + (self.c2 * depth_m * depth_m)
        voltage = self._clip_voltage(float(voltage))

        self._last_voltage = float(voltage)
        return self._last_voltage

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Infer contact force from a voltage reading via polynomial inversion."""
        try:
            voltage = _float_force(reading)
        except (TypeError, ValueError, IndexError):
            return 0.0

        voltage = self._clip_voltage(voltage)

        if abs(self.c2) <= 1e-12:
            if abs(self.c1) <= 1e-12:
                depth_m = 0.0
            else:
                depth_m = (voltage - self.c0) / self.c1
        else:
            a = self.c2
            b = self.c1
            c = self.c0 - voltage
            disc = max(0.0, (b * b) - (4.0 * a * c))
            sqrt_disc = math.sqrt(disc)
            root1 = (-b + sqrt_disc) / (2.0 * a)
            root2 = (-b - sqrt_disc) / (2.0 * a)
            candidates = [r for r in (root1, root2) if math.isfinite(r)]
            positives = [r for r in candidates if r >= 0.0]
            depth_m = min(positives) if positives else 0.0

        force_n = max(0.0, float(depth_m) * self.stiffness_n_per_m)
        if force_n <= self.force_deadzone_n:
            return 0.0
        return float(force_n)

    def signal_vector(self) -> np.ndarray:
        """Return the last computed voltage as a single-element diagnostic vector."""
        return np.array([self._last_voltage], dtype=np.float64)

    def reset(self) -> None:
        """Clear internal state for a new episode."""
        self._last_voltage = 0.0
        self._last_depth_m = 0.0
        self._warned_missing_dt = False

    @staticmethod
    def aggregate_channel_forces(channel_forces: np.ndarray) -> float:
        """Aggregate per-channel signed forces into a single raw aggregate.

        Implements the multi-channel aggregation contract from
        ``docs/reference/n1-equation-sheet.md``:

        * **1 channel** -- direct pass-through.
        * **2 channels** -- adaptive blend between mean and max using a
          spread-based weight:
          ``blend = clip(|Fmax - Fmin| / 1.2, 0, 1)``
          ``F_agg = blend * Fmax + (1 - blend) * Favg``
        * **3+ channels** -- robust blend:
          ``F_agg = 0.65 * Q25 + 0.35 * mean``
        """
        forces = np.asarray(channel_forces, dtype=np.float64).ravel()
        n_channels = forces.size

        if n_channels == 0:
            return 0.0

        if n_channels == 1:
            return float(forces[0])

        if n_channels == 2:
            f0, f1 = float(forces[0]), float(forces[1])
            f_avg = (f0 + f1) * 0.5
            f_max = max(f0, f1)
            f_min = min(f0, f1)
            blend = min(max(abs(f_max - f_min) / 1.2, 0.0), 1.0)
            return blend * f_max + (1.0 - blend) * f_avg

        q25 = float(np.percentile(forces, 25))
        f_mean = float(np.mean(forces))
        return 0.65 * q25 + 0.35 * f_mean

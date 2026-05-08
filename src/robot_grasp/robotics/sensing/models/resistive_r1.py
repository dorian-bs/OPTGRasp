"""Piezoresistive force-sensing-resistor model (R1 family).

Role in runtime architecture:
    Quasi-static resistive transducer reading: force compresses a quantum-tunneling
    conductive polymer whose resistance falls as force grows; a fixed-resistor
    voltage divider produces the analogue output.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.defaults`` (DEFAULT_R1_* parameters)
Invariants and safety constraints:
    - Voltage outputs respect ``min_voltage_v`` / ``max_voltage_v`` when
      ``saturate_limits`` is True.
    - ``infer_force`` returns 0 N when the divider voltage is at or below the
      no-load level (no negative force estimates).
"""


from __future__ import annotations

from typing import Any, Mapping

import numpy as np

from .. import defaults as sensor_defaults
from ._base import BaseSensor, _float_force


__all__ = ["PiezoresistiveSensor"]


class PiezoresistiveSensor(BaseSensor):
    """Piezoresistive (FSR) sensor with power-law resistance and divider readout.

    Forward model (per timestep):
        R(F) = R0 / (1 + (F / F_ref) ** alpha)
        V    = V_cc * R_fixed / (R_fixed + R(F))

    On unloading the effective ``alpha`` is reduced by ``hysteresis_fraction``,
    producing a load/unload loop similar to commercial FSR datasheets which
    typically show 5-15 % hysteresis. Optional white voltage noise is added
    after the divider with std-dev ``noise_v_rms``.
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        r0_ohms: float = sensor_defaults.DEFAULT_R1_R0_OHMS,
        r_fixed_ohms: float = sensor_defaults.DEFAULT_R1_R_FIXED_OHMS,
        v_cc_v: float = sensor_defaults.DEFAULT_R1_V_CC_V,
        alpha: float = sensor_defaults.DEFAULT_R1_ALPHA,
        f_ref_n: float = sensor_defaults.DEFAULT_R1_F_REF_N,
        hysteresis_fraction: float = sensor_defaults.DEFAULT_R1_HYSTERESIS_FRACTION,
        noise_v_rms: float = sensor_defaults.DEFAULT_R1_NOISE_V_RMS,
        min_voltage_v: float | None = sensor_defaults.DEFAULT_R1_MIN_VOLTAGE_V,
        max_voltage_v: float | None = sensor_defaults.DEFAULT_R1_MAX_VOLTAGE_V,
        rng_seed: int | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.r0_ohms = max(1.0, float(r0_ohms))
        self.r_fixed_ohms = max(1.0, float(r_fixed_ohms))
        self.v_cc_v = float(v_cc_v)
        self.alpha = max(1e-3, float(alpha))
        self.f_ref_n = max(1e-9, float(f_ref_n))
        self.hysteresis_fraction = min(max(float(hysteresis_fraction), 0.0), 1.0)
        self.noise_v_rms = max(0.0, float(noise_v_rms))
        self.vmin = None if min_voltage_v is None else float(min_voltage_v)
        self.vmax = None if max_voltage_v is None else float(max_voltage_v)

        self._rng = np.random.default_rng(rng_seed)
        self._prev_force: float = 0.0
        self._last_effective_alpha: float = self.alpha
        self._last_voltage: float = self._divider_voltage(0.0, self.alpha)

    @staticmethod
    def _resistance(force_n: float, r0_ohms: float, alpha: float, f_ref_n: float) -> float:
        return r0_ohms / (1.0 + (max(0.0, force_n) / f_ref_n) ** alpha)

    def _divider_voltage(self, force_n: float, effective_alpha: float) -> float:
        r_polymer = self._resistance(force_n, self.r0_ohms, effective_alpha, self.f_ref_n)
        return self.v_cc_v * self.r_fixed_ohms / (self.r_fixed_ohms + r_polymer)

    def _clip_voltage(self, voltage_v: float) -> float:
        if not self.saturate_limits:
            return float(voltage_v)
        out = float(voltage_v)
        if self.vmin is not None:
            out = max(out, self.vmin)
        if self.vmax is not None:
            out = min(out, self.vmax)
        return out

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Map applied force through the FSR power law and divider to a voltage."""
        _ = dt
        _ = context
        force_n = max(0.0, _float_force(ideal_force))

        effective_alpha = self.alpha
        if force_n < self._prev_force and self.hysteresis_fraction > 0.0:
            effective_alpha = max(1e-3, effective_alpha * (1.0 - self.hysteresis_fraction))

        voltage = self._divider_voltage(force_n, effective_alpha)
        if self.noise_v_rms > 0.0:
            voltage += float(self._rng.normal(0.0, self.noise_v_rms))

        self._prev_force = force_n
        self._last_effective_alpha = effective_alpha
        self._last_voltage = self._clip_voltage(voltage)
        return self._last_voltage

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Invert the divider/power-law to recover an applied force estimate."""
        try:
            voltage = self._clip_voltage(_float_force(reading))
        except (TypeError, ValueError, IndexError):
            return 0.0

        effective_alpha = max(1e-3, float(self._last_effective_alpha))
        v_unloaded = self._divider_voltage(0.0, effective_alpha)
        if voltage <= v_unloaded:
            return 0.0
        # Clamp voltage just below V_cc so the divider inversion below cannot
        # blow up to ``+inf`` (which would propagate as NaN through downstream
        # filters). The resulting force is large but finite, matching how a
        # real ADC saturates near the rail.
        voltage = min(voltage, self.v_cc_v - 1e-6)

        # Solve V = V_cc * R_fixed / (R_fixed + R) for R, then R for F.
        r_polymer = self.r_fixed_ohms * (self.v_cc_v / voltage - 1.0)
        if r_polymer <= 0.0:
            return 0.0
        ratio = self.r0_ohms / r_polymer - 1.0
        if ratio <= 0.0:
            return 0.0
        return float(self.f_ref_n * ratio ** (1.0 / effective_alpha))

    def signal_vector(self) -> np.ndarray:
        """Return the latest divider voltage as a single-element vector."""
        return np.array([self._last_voltage], dtype=np.float64)

    def reset(self) -> None:
        """Clear hysteresis state and reset cached unloaded voltage."""
        self._prev_force = 0.0
        self._last_effective_alpha = self.alpha
        self._last_voltage = self._divider_voltage(0.0, self.alpha)

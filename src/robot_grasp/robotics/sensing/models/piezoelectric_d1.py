"""Piezoelectric (PVDF/PZT) dynamic force sensor model (D1 family).

Role in runtime architecture:
    Dynamic charge-mode transducer: charge Q = d33 * F * n drives a parallel
    R_i || C_s network. The sensor cannot hold static charge so its output
    behaves as a high-pass filter on the applied force.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.defaults`` (DEFAULT_D1_* parameters)
Invariants and safety constraints:
    - The forward step requires a finite ``dt``; when it is missing or zero
      the previous voltage is held (no spurious deltas).
    - ``infer_force`` performs a rate-based inversion of the high-pass
      dynamics: ``dF`` is recovered from the discrete voltage update and
      accumulated through a bounded leaky integrator. The estimate decays
      toward zero during sustained static contact, honouring the physical
      static-blindness invariant of a real piezoelectric sensor.
"""


from __future__ import annotations

import math
from typing import Any, Mapping

import numpy as np

from .. import defaults as sensor_defaults
from ._base import BaseSensor, _float_force


__all__ = ["PiezoelectricSensor"]


class PiezoelectricSensor(BaseSensor):
    """High-pass piezoelectric force sensor (D1 family).

    Discrete update derived from the equivalent circuit
    ``dV/dt + V / tau = (d33 * n / C_s) * dF/dt`` with tau = R_i * C_s using
    backward-Euler:

        V_new = (V_old + g * (F_new - F_old)) / (1 + dt / tau)

    where ``g = d33 * n / C_s`` is the sensitivity (V/N) and ``tau`` is the
    high-pass time constant. Units in the constructor are the engineering ones
    (pC/N, nF, GOhm) and converted to SI internally.
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        d33_pcn: float = sensor_defaults.DEFAULT_D1_D33_PCN,
        c_s_nf: float = sensor_defaults.DEFAULT_D1_C_S_NF,
        r_i_gohm: float = sensor_defaults.DEFAULT_D1_R_I_GOHM,
        n_stack: int = sensor_defaults.DEFAULT_D1_N_STACK,
        noise_v_rms: float = sensor_defaults.DEFAULT_D1_NOISE_V_RMS,
        min_voltage_v: float | None = sensor_defaults.DEFAULT_D1_MIN_VOLTAGE_V,
        max_voltage_v: float | None = sensor_defaults.DEFAULT_D1_MAX_VOLTAGE_V,
        integrator_leak_tau_s: float = sensor_defaults.DEFAULT_D1_INTEGRATOR_LEAK_TAU_S,
        rng_seed: int | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.d33_c_per_n = float(d33_pcn) * 1.0e-12  # pC/N -> C/N
        self.c_s_f = max(1e-15, float(c_s_nf) * 1.0e-9)  # nF -> F
        self.r_i_ohm = max(1.0, float(r_i_gohm) * 1.0e9)  # GOhm -> Ohm
        self.n_stack = max(1, int(n_stack))
        self.noise_v_rms = max(0.0, float(noise_v_rms))
        self.vmin = None if min_voltage_v is None else float(min_voltage_v)
        self.vmax = None if max_voltage_v is None else float(max_voltage_v)
        self.integrator_leak_tau_s = max(1e-6, float(integrator_leak_tau_s))

        self._rng = np.random.default_rng(rng_seed)
        self._tau_s: float = self.r_i_ohm * self.c_s_f
        # V/N sensitivity from charge-mode equivalent circuit.
        self._sensitivity_v_per_n: float = (self.d33_c_per_n * self.n_stack) / self.c_s_f
        self._prev_force_n: float = 0.0
        self._voltage_v: float = 0.0
        self._infer_prev_voltage_v: float = 0.0
        self._integrated_force_n: float = 0.0
        self._last_step_prev_voltage_v: float = 0.0
        self._last_step_prev_integrated_force_n: float = 0.0
        self._last_step_decay: float = 1.0
        self._last_step_leak: float = 1.0
        self._last_step_has_inverse: bool = False

    @property
    def tau_s(self) -> float:
        """RC high-pass time constant ``R_i * C_s`` in seconds."""
        return self._tau_s

    @property
    def sensitivity_v_per_n(self) -> float:
        """Voltage sensitivity to force step ``d33 * n / C_s`` in V/N."""
        return self._sensitivity_v_per_n

    def _clip_voltage(self, voltage_v: float) -> float:
        if not self.saturate_limits:
            return float(voltage_v)
        out = float(voltage_v)
        if self.vmin is not None:
            out = max(out, self.vmin)
        if self.vmax is not None:
            out = min(out, self.vmax)
        return out

    def _integrate_voltage_reading(
        self,
        *,
        measured_voltage_v: float,
        prev_voltage_v: float,
        prev_integrated_force_n: float,
        decay: float,
        leak: float,
    ) -> float:
        """Invert one high-pass voltage sample into the leaky force estimate."""

        if abs(self._sensitivity_v_per_n) <= 1e-12:
            delta_force_recovered = 0.0
        else:
            delta_force_recovered = (
                float(measured_voltage_v) * float(decay) - float(prev_voltage_v)
            ) / self._sensitivity_v_per_n
        return float((float(leak) * float(prev_integrated_force_n)) + delta_force_recovered)

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Step the high-pass dynamics and return the new sensor voltage."""
        _ = context
        force_n = _float_force(ideal_force)

        try:
            dt_s = None if dt is None else max(0.0, float(dt))
        except (TypeError, ValueError):
            dt_s = None

        delta_force = force_n - self._prev_force_n
        if dt_s is None or dt_s <= 0.0:
            voltage = self._voltage_v
        else:
            decay = 1.0 + (dt_s / self._tau_s)
            voltage = (self._voltage_v + self._sensitivity_v_per_n * delta_force) / decay

        if self.noise_v_rms > 0.0:
            voltage += float(self._rng.normal(0.0, self.noise_v_rms))

        measured_voltage = self._clip_voltage(voltage)

        if dt_s is not None and dt_s > 0.0:
            decay = 1.0 + (dt_s / self._tau_s)
            leak = math.exp(-dt_s / self.integrator_leak_tau_s)
            prev_infer_voltage = self._infer_prev_voltage_v
            prev_integrated_force = self._integrated_force_n
            self._last_step_prev_voltage_v = prev_infer_voltage
            self._last_step_prev_integrated_force_n = prev_integrated_force
            self._last_step_decay = decay
            self._last_step_leak = leak
            self._last_step_has_inverse = True
            self._integrated_force_n = self._integrate_voltage_reading(
                measured_voltage_v=measured_voltage,
                prev_voltage_v=prev_infer_voltage,
                prev_integrated_force_n=prev_integrated_force,
                decay=decay,
                leak=leak,
            )
            self._infer_prev_voltage_v = measured_voltage
        else:
            self._last_step_has_inverse = False

        self._voltage_v = measured_voltage
        self._prev_force_n = force_n
        return self._voltage_v

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Return the rate-inverted, bounded-integrator force estimate.

        The inversion recovers ``dF`` per step from the discrete high-pass
        update and accumulates it through a leaky integrator with time
        constant ``integrator_leak_tau_s``. The estimate tracks the applied
        force during dynamic phases and decays toward zero under sustained
        static contact, mirroring the physical static-blindness of charge-mode
        piezoelectric sensors. When the runtime injects measurement noise after
        ``read``, the supplied ``reading`` replaces the clean voltage for the
        current inverse step so plotted/controller force estimates remain
        measurement-driven.
        """

        if not self._last_step_has_inverse:
            return float(self._integrated_force_n)

        try:
            measured_voltage = _float_force(reading)
        except (IndexError, TypeError, ValueError):
            return float(self._integrated_force_n)
        if not math.isfinite(measured_voltage):
            return float(self._integrated_force_n)

        self._integrated_force_n = self._integrate_voltage_reading(
            measured_voltage_v=measured_voltage,
            prev_voltage_v=self._last_step_prev_voltage_v,
            prev_integrated_force_n=self._last_step_prev_integrated_force_n,
            decay=self._last_step_decay,
            leak=self._last_step_leak,
        )
        self._infer_prev_voltage_v = measured_voltage
        return float(self._integrated_force_n)

    def signal_vector(self) -> np.ndarray:
        """Return the latest sensor voltage as a single-element vector."""
        return np.array([self._voltage_v], dtype=np.float64)

    def reset(self) -> None:
        """Clear voltage, previous force and the leaky integrator state."""
        self._prev_force_n = 0.0
        self._voltage_v = 0.0
        self._infer_prev_voltage_v = 0.0
        self._integrated_force_n = 0.0
        self._last_step_prev_voltage_v = 0.0
        self._last_step_prev_integrated_force_n = 0.0
        self._last_step_decay = 1.0
        self._last_step_leak = 1.0
        self._last_step_has_inverse = False

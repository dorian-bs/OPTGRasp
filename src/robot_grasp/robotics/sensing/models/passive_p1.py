"""Passive mechanical fingertip sensor (P1 family).

Role in runtime architecture:
    Model the quasi-static force response of a passive elastomeric fingertip
    with first-order compliance and direction-dependent hysteresis.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.defaults`` (DEFAULT_P1_* parameters)
Invariants and safety constraints:
    - Outputs respect the optional ``min_force_n`` / ``max_force_n`` envelope
      when ``saturate_limits`` is True.
    - ``reset`` must restore loading/unloading state to the unloaded baseline.
"""


from __future__ import annotations

import math
from typing import Any, Mapping

import numpy as np

from .. import defaults as sensor_defaults
from ._base import BaseSensor, _float_force


__all__ = ["PassiveMechanicalSensor"]


class PassiveMechanicalSensor(BaseSensor):
    """Passive mechanical fingertip sensor (P1 family).

    Implements a first-order low-pass compliance filter with direction-dependent
    hysteresis and material-dependent soft saturation.  This is a REAL sensing
    model replacing the former IdealSensor alias for the P1 family.

    Forward model:
        F_sensed = alpha * F_applied + (1 - alpha) * F_prev

    where *alpha* derives from the material Young's modulus and contact
    frequency.  During unloading the effective alpha is reduced by the
    hysteresis loss fraction, producing a loading/unloading loop that
    encloses a non-zero area proportional to the dissipated energy.

    Saturation is applied via a smooth ``tanh`` soft-clamp at a
    material-dependent force ceiling so gradients remain finite.

    Temperature context is read but identity-scaled (placeholder for
    Phase 2.7 thermal coupling).
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        young_modulus_pa: float = sensor_defaults.DEFAULT_P1_YOUNG_MODULUS_PA,
        contact_frequency_hz: float = sensor_defaults.DEFAULT_P1_CONTACT_FREQUENCY_HZ,
        compliance_reference_pa: float = sensor_defaults.DEFAULT_P1_COMPLIANCE_REFERENCE_PA,
        hysteresis_loss_fraction: float = sensor_defaults.DEFAULT_P1_HYSTERESIS_LOSS_FRACTION,
        saturation_ceiling_n: float = sensor_defaults.DEFAULT_P1_SATURATION_CEILING_N,
        min_force_n: float | None = None,
        max_force_n: float | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self._young_modulus_pa = max(1.0, float(young_modulus_pa))
        self._contact_frequency_hz = max(1.0, float(contact_frequency_hz))
        self._compliance_reference_pa = max(1.0, float(compliance_reference_pa))
        self._hysteresis_loss_fraction = min(max(float(hysteresis_loss_fraction), 0.0), 1.0)
        self._saturation_ceiling_n = max(0.0, float(saturation_ceiling_n))
        self.min_force_n = None if min_force_n is None else float(min_force_n)
        self.max_force_n = None if max_force_n is None else float(max_force_n)

        self._prev_force: float = 0.0
        self._prev_sensed: float = 0.0
        self._prev_sensed_pre_step: float = 0.0
        self._last_context: Mapping[str, Any] | None = None

        freq_scale = max(1e-6, self._contact_frequency_hz / sensor_defaults.DEFAULT_P1_REFERENCE_FREQUENCY_HZ)
        effective_ref = self._compliance_reference_pa / freq_scale
        self._compliance_alpha_cached = float(self._young_modulus_pa / (self._young_modulus_pa + effective_ref))

    @property
    def compliance_alpha(self) -> float:
        """Compliance filter coefficient derived from Young's modulus and contact frequency."""
        return self._compliance_alpha_cached

    def _soft_saturate(self, force_n: float) -> float:
        """Soft-clamp force at material-dependent ceiling using tanh."""
        if self._saturation_ceiling_n <= 0.0:
            return force_n
        return float(self._saturation_ceiling_n * math.tanh(force_n / self._saturation_ceiling_n))

    def _clip_force(self, value: float) -> float:
        """Apply hard min/max force limits when saturation is enabled."""
        if not self.saturate_limits:
            return value
        out = float(value)
        if self.min_force_n is not None:
            out = max(out, self.min_force_n)
        if self.max_force_n is not None:
            out = min(out, self.max_force_n)
        return out

    @staticmethod
    def _temperature_scale(context: Mapping[str, Any] | None) -> float:
        """Temperature scaling placeholder -- identity for Phase 2.7."""
        if isinstance(context, Mapping):
            _ = context.get("temperature_c", sensor_defaults.DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C)
        return 1.0

    def _effective_alpha(self, *, loading: bool) -> float:
        alpha = self.compliance_alpha
        if not loading:
            alpha *= (1.0 - self._hysteresis_loss_fraction)
        return float(alpha)

    def _invert_soft_saturate(self, sensed_n: float) -> float:
        if self._saturation_ceiling_n <= 0.0:
            return sensed_n
        ratio = sensed_n / self._saturation_ceiling_n
        eps = 1.0 - 1e-9
        ratio = max(-eps, min(eps, ratio))
        return float(self._saturation_ceiling_n * math.atanh(ratio))

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Filter applied force through compliance, hysteresis, and soft saturation."""
        _ = dt
        force_n = _float_force(ideal_force)

        temp_scale = self._temperature_scale(context)
        force_n *= temp_scale

        force_n = self._soft_saturate(force_n)

        alpha = self._effective_alpha(loading=force_n >= self._prev_force)

        prev_sensed = self._prev_sensed
        sensed = alpha * force_n + (1.0 - alpha) * prev_sensed

        self._prev_force = force_n
        self._prev_sensed_pre_step = prev_sensed
        self._prev_sensed = sensed
        self._last_context = context

        return self._clip_force(sensed)

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Invert the compliance + hysteresis + soft-saturation chain."""
        sensed = _float_force(reading)
        prev_sensed = self._prev_sensed_pre_step
        loading = sensed >= prev_sensed
        alpha = self._effective_alpha(loading=loading)
        if alpha <= 1e-9:
            recovered_filtered = sensed
        else:
            recovered_filtered = (sensed - (1.0 - alpha) * prev_sensed) / alpha
        recovered = self._invert_soft_saturate(recovered_filtered)
        temp_scale = self._temperature_scale(self._last_context)
        if abs(temp_scale) > 1e-9:
            recovered /= temp_scale
        return self._clip_force(recovered)

    def signal_vector(self) -> np.ndarray:
        """Return the latest sensed force as a single-element vector."""
        return np.array([self._prev_sensed], dtype=np.float64)

    def reset(self) -> None:
        """Clear all hysteresis and compliance filter state."""
        self._prev_force = 0.0
        self._prev_sensed = 0.0
        self._prev_sensed_pre_step = 0.0
        self._last_context = None

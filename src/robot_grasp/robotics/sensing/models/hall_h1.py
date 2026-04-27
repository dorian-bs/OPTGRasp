"""Hall-effect magnetic tactile sensor (H1 family).

Role in runtime architecture:
    Multi-axis non-contact sensor: a small permanent magnet embedded in an
    elastomer is displaced by contact, modulating the magnetic field at a
    fixed Hall element. Output is a 3-component voltage vector proportional
    to the local field (Bx, By, Bz).
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.defaults`` (DEFAULT_H1_* parameters)
Invariants and safety constraints:
    - Outputs respect ``min_voltage_v`` / ``max_voltage_v`` element-wise when
      ``saturate_limits`` is True.
    - Falls back to single-axis ``Bz`` when ``contact_xy`` is missing from
      context (logged at debug level, never silent failure).
    - ``infer_force`` recovers normal force from the axial ``Bz`` channel
      only; lateral shear information present in ``Bx``/``By`` must be read
      from ``signal_vector`` and post-processed by the caller.
"""


from __future__ import annotations

import logging
import math
from typing import Any, Mapping

import numpy as np

from .. import defaults as sensor_defaults
from ._base import BaseSensor, _float_force


__all__ = ["HallEffectSensor"]


# Vacuum permeability mu0 / (4 * pi) -- prefactor for the dipole expressions.
_MU0_OVER_4PI = 1.0e-7

logger = logging.getLogger(__name__)


class HallEffectSensor(BaseSensor):
    """Three-axis Hall-effect tactile sensor with dipole field model.

    The magnet is at position ``(x, y, z)`` with ``z = z0 + d`` where
    ``z0 = rest_offset_m`` and ``d = F / k_elast`` (elastomer compression in
    the surface-normal direction). Lateral position derives from
    ``contact_xy`` divided by ``lateral_k``.

    For a magnetic moment ``m`` aligned with the sensor's z-axis the field
    components at the Hall element placed at the origin are:

        B_z = (mu0 / 4 pi) * m * (3 z^2 - r^2) / r^5
        B_x = (mu0 / 4 pi) * m * 3 x z / r^5
        B_y = (mu0 / 4 pi) * m * 3 y z / r^5

    with ``r = sqrt(x^2 + y^2 + z^2)``. The Hall voltage is
    ``V = k_hall * B`` per axis, with optional white field noise.
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        magnet_moment_am2: float = sensor_defaults.DEFAULT_H1_MAGNET_MOMENT_AM2,
        rest_offset_m: float = sensor_defaults.DEFAULT_H1_REST_OFFSET_M,
        k_hall_v_per_t: float = sensor_defaults.DEFAULT_H1_K_HALL_V_PER_T,
        k_elast_n_per_m: float = sensor_defaults.DEFAULT_H1_K_ELAST_N_PER_M,
        lateral_k_n_per_m: float = sensor_defaults.DEFAULT_H1_LATERAL_K_N_PER_M,
        noise_t_rms: float = sensor_defaults.DEFAULT_H1_NOISE_T_RMS,
        min_voltage_v: float | None = sensor_defaults.DEFAULT_H1_MIN_VOLTAGE_V,
        max_voltage_v: float | None = sensor_defaults.DEFAULT_H1_MAX_VOLTAGE_V,
        rng_seed: int | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.magnet_moment_am2 = float(magnet_moment_am2)
        self.rest_offset_m = max(1e-6, float(rest_offset_m))
        self.k_hall_v_per_t = float(k_hall_v_per_t)
        self.k_elast_n_per_m = max(1e-6, float(k_elast_n_per_m))
        self.lateral_k_n_per_m = max(1e-6, float(lateral_k_n_per_m))
        self.noise_t_rms = max(0.0, float(noise_t_rms))
        self.vmin = None if min_voltage_v is None else float(min_voltage_v)
        self.vmax = None if max_voltage_v is None else float(max_voltage_v)

        self._rng = np.random.default_rng(rng_seed)
        self._last_field_t = np.zeros(3, dtype=np.float64)
        self._last_voltage_v = np.zeros(3, dtype=np.float64)
        self._last_force_n: float = 0.0

    @staticmethod
    def _coerce_xy(context: Mapping[str, Any] | None) -> tuple[float, float] | None:
        if not isinstance(context, Mapping):
            return None
        raw = context.get("contact_xy", None)
        if raw is None:
            raw = context.get("contact_surface_xy", None)
        if raw is None:
            return None
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            return float(raw[0]), float(raw[1])
        arr = np.asarray(raw, dtype=np.float64).reshape(-1)
        if arr.size < 2:
            return None
        return float(arr[0]), float(arr[1])

    def _coerce_compression_m(self, context: Mapping[str, Any] | None, force_n: float) -> float:
        if isinstance(context, Mapping):
            try:
                depth = float(context.get("compression_depth_m", float("nan")))
                if math.isfinite(depth) and depth >= 0.0:
                    return depth
            except (TypeError, ValueError):
                pass
        return max(0.0, force_n) / self.k_elast_n_per_m

    def _dipole_field(self, x: float, y: float, z: float) -> np.ndarray:
        r2 = x * x + y * y + z * z
        if r2 <= 0.0:
            return np.zeros(3, dtype=np.float64)
        r = math.sqrt(r2)
        r5 = r2 * r2 * r
        prefactor = _MU0_OVER_4PI * self.magnet_moment_am2
        bx = prefactor * 3.0 * x * z / r5
        by = prefactor * 3.0 * y * z / r5
        bz = prefactor * (3.0 * z * z - r2) / r5
        return np.array([bx, by, bz], dtype=np.float64)

    def _clip_voltage(self, voltage: np.ndarray) -> np.ndarray:
        if not self.saturate_limits:
            return voltage
        out = np.array(voltage, dtype=np.float64, copy=True)
        if self.vmin is not None:
            np.maximum(out, self.vmin, out=out)
        if self.vmax is not None:
            np.minimum(out, self.vmax, out=out)
        return out

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Compute the Hall voltage scalar (Bz axis) and update the field vector.

        The scalar return value is the Hall voltage along the surface-normal
        ``z`` axis; the full 3-component voltage vector is exposed via
        ``signal_vector``.
        """
        _ = dt
        force_n = max(0.0, _float_force(ideal_force))
        self._last_force_n = force_n

        compression_m = self._coerce_compression_m(context, force_n)
        z = self.rest_offset_m + compression_m

        xy = self._coerce_xy(context)
        if xy is None:
            logger.debug(
                "H1 sensor missing contact_xy in context; collapsing to single-axis",
                extra={"event": "h1_sensor_missing_contact_xy"},
            )
            x, y = 0.0, 0.0
        else:
            # Treat ``contact_xy`` as the in-plane shear force (N) and back out
            # magnet displacement via the lateral elastomer stiffness.
            x = float(xy[0]) / self.lateral_k_n_per_m
            y = float(xy[1]) / self.lateral_k_n_per_m

        field = self._dipole_field(x, y, z)
        if self.noise_t_rms > 0.0:
            field = field + self._rng.normal(0.0, self.noise_t_rms, size=3)

        self._last_field_t = field
        voltage = self.k_hall_v_per_t * field
        self._last_voltage_v = self._clip_voltage(voltage)
        return float(self._last_voltage_v[2])

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Estimate the normal force from the current Bz magnitude.

        Inverts ``B_z(z) = (mu0/4pi) * m * 2 / z^3`` (axial, x = y = 0) to get
        ``z`` then derives ``F = k_elast * (z - z0)``. When the reading is
        below the rest-state baseline the return value is clamped to 0 N.
        """
        try:
            bz = _float_force(reading) / self.k_hall_v_per_t if self.k_hall_v_per_t != 0.0 else 0.0
        except (TypeError, ValueError, IndexError, ZeroDivisionError):
            bz = 0.0

        prefactor = _MU0_OVER_4PI * self.magnet_moment_am2
        # On-axis dipole: Bz = prefactor * 2 / z^3  ->  z = (2 * prefactor / Bz)^{1/3}
        if abs(bz) <= 1e-30 or prefactor == 0.0:
            return 0.0
        sign = 1.0 if bz > 0.0 else -1.0
        z_cubed = (2.0 * prefactor) / (sign * bz)
        if z_cubed <= 0.0:
            return 0.0
        z = z_cubed ** (1.0 / 3.0)
        compression = z - self.rest_offset_m
        if compression <= 0.0:
            return 0.0
        return float(self.k_elast_n_per_m * compression)

    def signal_vector(self) -> np.ndarray:
        """Return the full 3-axis Hall voltage vector (Vx, Vy, Vz)."""
        return self._last_voltage_v.copy()

    def reset(self) -> None:
        """Clear the cached field, voltage, and force state."""
        self._last_field_t = np.zeros(3, dtype=np.float64)
        self._last_voltage_v = np.zeros(3, dtype=np.float64)
        self._last_force_n = 0.0

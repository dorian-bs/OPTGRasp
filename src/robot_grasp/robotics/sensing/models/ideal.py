"""Ideal pass-through sensor model (IDEAL family).

Role in runtime architecture:
    Provide the realism baseline: ideal force in equals ideal force out, with
    optional saturation clipping. Used as the default fallback when other
    families fail to resolve.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.models._base.BaseSensor``
Invariants and safety constraints:
    - When ``saturate_limits`` is True, outputs must respect ``min_force_n`` /
      ``max_force_n`` for both scalar and array inputs.
    - No internal state -- ``reset`` is a no-op.
"""


from __future__ import annotations

from typing import Any, Mapping

import numpy as np

from ._base import BaseSensor


__all__ = ["IdealSensor"]


class IdealSensor(BaseSensor):
    """Perfect pass-through sensor covering ideal baseline.

    No electrical signal is produced; reading/inference are pass-through in
    force units with optional saturation limits.
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        min_force_n: float | None = None,
        max_force_n: float | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.min_force_n = None if min_force_n is None else float(min_force_n)
        self.max_force_n = None if max_force_n is None else float(max_force_n)

    def _clip_force(self, values: Any) -> Any:
        if not self.saturate_limits:
            return values
        if isinstance(values, (int, float)):
            out = float(values)
            if self.min_force_n is not None:
                out = max(out, self.min_force_n)
            if self.max_force_n is not None:
                out = min(out, self.max_force_n)
            return out
        out = np.asarray(values, dtype=np.float64)
        if self.min_force_n is not None:
            out = np.maximum(out, self.min_force_n)
        if self.max_force_n is not None:
            out = np.minimum(out, self.max_force_n)
        return out

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> Any:
        """Read raw force directly from MuJoCo sensordata and apply optional saturation clipping."""
        _ = dt
        _ = context
        if isinstance(ideal_force, (int, float)):
            return self._clip_force(float(ideal_force))
        arr = self._clip_force(np.asarray(ideal_force, dtype=np.float64))
        if arr.ndim == 0:
            return float(arr)
        return arr

    def infer_force(self, reading: float | np.ndarray) -> Any:
        """Return the reading unchanged since ideal readings are already in newtons."""
        if isinstance(reading, (int, float)):
            return self._clip_force(float(reading))
        arr = self._clip_force(np.asarray(reading, dtype=np.float64))
        if arr.ndim == 0:
            return float(arr)
        return arr

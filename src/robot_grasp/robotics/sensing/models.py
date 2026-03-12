"""Minimal sensor abstractions for an ideal-only sensing baseline.

The previous empirical/physics sensor modeling stack was intentionally removed.
This module provides only the interfaces needed to keep runtime simulation stable
while a new sensor pipeline is implemented from scratch.
"""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np


class BaseSensor:
    """Base sensor interface used by runtime sensing pipelines."""

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None):
        raise NotImplementedError

    def infer_force(self, reading):
        raise NotImplementedError

    def reset(self) -> None:
        return None


class IdealSensor(BaseSensor):
    """Perfect pass-through sensor used as the temporary global baseline."""

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None):
        _ = dt
        _ = context
        arr = np.asarray(ideal_force, dtype=np.float64)
        if arr.ndim == 0:
            return float(arr)
        return arr

    def infer_force(self, reading):
        arr = np.asarray(reading, dtype=np.float64)
        if arr.ndim == 0:
            return float(arr)
        return arr

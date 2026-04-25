"""Base sensor interface and shared scalar coercion helper.

Role in runtime architecture:
    Define the contract every concrete sensor model implements so the physics
    thread observation pipeline and controller force inference path can treat
    sensors polymorphically.
Key collaborators:
    - ``robot_grasp.robotics.sensing.models.ideal.IdealSensor``
    - ``robot_grasp.robotics.sensing.models.passive_p1.PassiveMechanicalSensor``
    - ``robot_grasp.robotics.sensing.models.pneumatic_n1.AnalyticalPneumaticSensor``
    - ``robot_grasp.robotics.sensing.models.surrogate_a2.SurrogateSensor``
    - ``robot_grasp.robotics.sensing.models.resistive_r1.PiezoresistiveSensor``
    - ``robot_grasp.robotics.sensing.models.piezoelectric_d1.PiezoelectricSensor``
    - ``robot_grasp.robotics.sensing.models.hall_h1.HallEffectSensor``
Invariants and safety constraints:
    - Subclasses must keep ``read`` and ``infer_force`` numerically stable for
      finite scalar and ndarray inputs.
    - ``signal_vector`` returns a (possibly empty) ndarray; never ``None``.
"""


from __future__ import annotations

from typing import Any, Mapping

import numpy as np


__all__ = ["BaseSensor", "_float_force"]


def _float_force(value: float | np.ndarray) -> float:
    """Fast scalar coercion -- avoids np.asarray when input is already a number."""
    if isinstance(value, (int, float)):
        return float(value)
    return float(np.asarray(value, dtype=np.float64).reshape(-1)[0])


class BaseSensor:
    """Base sensor interface used by runtime sensing pipelines."""

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> Any:
        """Process a raw force sample through this sensor's forward model."""
        raise NotImplementedError

    def infer_force(self, reading: float | np.ndarray) -> Any:
        """Map a sensor reading back to an estimated contact force in newtons."""
        raise NotImplementedError

    def signal_vector(self) -> np.ndarray:
        """Return the latest high-dimensional signal output for this sensor."""

        return np.zeros((0,), dtype=np.float64)

    def reset(self) -> None:
        """Clear all internal state so the sensor behaves as freshly constructed."""
        return None

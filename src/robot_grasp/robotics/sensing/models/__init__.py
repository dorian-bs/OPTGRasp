"""Concrete sensor model implementations for each tactile family.

Role in runtime architecture:
    Provide the per-timestep read/infer_force/signal_vector/reset interface
    consumed by the physics thread observation pipeline and controller force
    inference path. One file per family enforces the 1000-line module cap and
    keeps each transduction principle isolated.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory`` (instantiates models from config)
    - ``robot_grasp.robotics.sensing.defaults`` (default parameters per family)
Invariants and safety constraints:
    - Sensor outputs must stay bounded by saturation limits when enabled.
    - Unknown or missing artifacts must degrade to deterministic fallback
      signals, never silent zeros.
    - The public symbols below are the canonical import surface; internal
      modules are private implementation detail.
"""


from __future__ import annotations

from ._base import BaseSensor, _float_force
from .ideal import IdealSensor
from .passive_p1 import PassiveMechanicalSensor
from .pneumatic_n1 import AnalyticalPneumaticSensor
from .surrogate_a2 import SurrogateSensor
from .resistive_r1 import PiezoresistiveSensor
from .piezoelectric_d1 import PiezoelectricSensor
from .hall_h1 import HallEffectSensor


__all__ = [
    "BaseSensor",
    "IdealSensor",
    "PassiveMechanicalSensor",
    "AnalyticalPneumaticSensor",
    "SurrogateSensor",
    "PiezoresistiveSensor",
    "PiezoelectricSensor",
    "HallEffectSensor",
    "_float_force",
]

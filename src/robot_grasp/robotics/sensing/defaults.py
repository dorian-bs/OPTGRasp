"""Facade re-export for tactile sensing defaults, constants, and calibration.

Role in runtime architecture:
    Thin re-export layer that preserves the original ``defaults`` import
    surface while delegating to the focused ``constants`` and ``calibration``
    sub-modules.
Key collaborators:
    - ``robot_grasp.robotics.sensing.constants`` (pure data)
    - ``robot_grasp.robotics.sensing.calibration`` (functions)
Invariants and safety constraints:
    - Every public name previously available from this module MUST remain
      importable from here to avoid breaking downstream consumers.
"""

from .constants import *  # noqa: F401,F403
from .calibration import *  # noqa: F401,F403

from .constants import (
    _PROCESSOR_BY_IMPLEMENTED_MODEL,
    _TIP_BODY_ALIASES,
    _TIP_MATERIAL_PROFILE_ALIASES,
)

from .calibration import (
    _calibration_curve_points,
    _piecewise_linear,
)

# Combine __all__ from both sub-modules so `from defaults import *` works.
import robot_grasp.robotics.sensing.constants as _constants_mod
import robot_grasp.robotics.sensing.calibration as _calibration_mod

__all__ = list(
    set(getattr(_constants_mod, "__all__", [n for n in dir(_constants_mod) if not n.startswith("_")]))
    | set(getattr(_calibration_mod, "__all__", [n for n in dir(_calibration_mod) if not n.startswith("_")]))
)

"""Runtime module for robot_grasp.robotics.control.inference.actuator_limits.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.config.xml.parser.parse_xml_root`
    - `robot_grasp.robotics.control.defaults`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""


from __future__ import annotations

from typing import Dict, Iterable, Optional, Tuple

from robot_grasp.config.xml.parser import parse_xml_root
from .. import defaults as control_defaults


def _parse_ctrlrange(ctrlrange: str) -> Optional[Tuple[float, float]]:
    if not ctrlrange:
        return None
    parts = str(ctrlrange).strip().split()
    if len(parts) < 2:
        return None
    try:
        lo = float(parts[0])
        hi = float(parts[1])
    except (TypeError, ValueError):
        return None
    if hi < lo:
        lo, hi = hi, lo
    return lo, hi


def _score_match(value: str, tokens: Iterable[str]) -> int:
    v = str(value or "").lower()
    return sum(1 for t in tokens if t and str(t).lower() in v)


def infer_position_actuator_ctrlrange(
    xml_rel_path: str,
    actuator_tokens: Iterable[str],
    joint_tokens: Iterable[str],
) -> Optional[Tuple[float, float]]:
    """Infer position actuator bounds by token matching actuator/joint names."""

    root = parse_xml_root(xml_rel_path)
    if root is None:
        return None

    actuator_block = root.find("actuator")
    if actuator_block is None:
        return None

    best = None
    best_score = -1

    for actuator in list(actuator_block):
        if actuator.tag != "position":
            continue

        ctrl = _parse_ctrlrange(actuator.get("ctrlrange", ""))
        if ctrl is None:
            continue

        name_score = _score_match(actuator.get("name", ""), actuator_tokens)
        joint_score = _score_match(actuator.get("joint", ""), joint_tokens)
        score = (2 * name_score) + joint_score
        if score > best_score:
            best_score = score
            best = ctrl

    return best if best_score > 0 else None


def infer_lift_target_bounds(xml_rel_path: str, default_bounds=control_defaults.DEFAULT_LIFT_BOUNDS) -> Tuple[float, float]:
    """Infer lift target bounds from XML position actuators with fallback defaults."""

    ctrl = infer_position_actuator_ctrlrange(
        xml_rel_path=xml_rel_path,
        actuator_tokens=("lift",),
        joint_tokens=("lift",),
    )
    if ctrl is None:
        return float(default_bounds[0]), float(default_bounds[1])
    return float(ctrl[0]), float(ctrl[1])


def infer_pid_gain_bounds(xml_rel_path: str) -> Dict[str, Tuple[float, float]]:
    """Return UI/runtime PID gain bounds.

    XML path is accepted for future specialization and kept for API stability.
    """

    _ = xml_rel_path
    bounds = dict(control_defaults.DEFAULT_PID_GAIN_BOUNDS)

    return bounds

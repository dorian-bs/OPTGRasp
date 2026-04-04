"""Runtime module for robot_grasp.robotics.control.inference.topology.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.config.xml.parser.read_custom_numeric`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""


from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple, Union

import mujoco

from robot_grasp.config.xml.parser import read_custom_numeric


@dataclass(frozen=True)
class BilateralTopology:
    """Left/right grouped actuator topology with per-side command directions."""

    left_indices: List[int]
    right_indices: List[int]
    left_dirs: List[float]
    right_dirs: List[float]


@dataclass(frozen=True)
class SingleActuatorTopology:
    """Single gripper actuator topology."""

    gripper_index: int


@dataclass(frozen=True)
class MultiActuatorTopology:
    """Ungrouped multi-actuator topology with per-actuator directions."""

    actuator_indices: List[int]
    actuator_dirs: List[float]


GripperTopology = Union[BilateralTopology, MultiActuatorTopology, SingleActuatorTopology]


def _read_xml_custom_numeric(xml_rel_path: str, keys: Sequence[str]) -> Optional[float]:
    return read_custom_numeric(xml_rel_path, keys)


def _actuator_name(model, idx: int) -> str:
    name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, int(idx))
    return str(name or "")


def _name_rank(name: str) -> Tuple[int, str]:
    n = name.lower()
    if "j1" in n or "prox" in n or "base" in n:
        return 0, n
    if "j2" in n or "dist" in n or "tip" in n:
        return 1, n
    return 2, n


def _default_side_signs(xml_rel_path: str) -> Tuple[float, float]:
    left_override = _read_xml_custom_numeric(xml_rel_path, ("gripper_left_sign", "left_gripper_sign"))
    right_override = _read_xml_custom_numeric(xml_rel_path, ("gripper_right_sign", "right_gripper_sign"))

    left_sign = -1.0 if left_override is None else (-1.0 if float(left_override) < 0.0 else 1.0)
    right_sign = 1.0 if right_override is None else (-1.0 if float(right_override) < 0.0 else 1.0)
    return left_sign, right_sign


def _default_generic_sign(xml_rel_path: str) -> float:
    generic_override = _read_xml_custom_numeric(xml_rel_path, ("gripper_sign", "gripper_generic_sign"))
    if generic_override is None:
        return -1.0
    return -1.0 if float(generic_override) < 0.0 else 1.0


def _gripper_like_indices(
    names: Sequence[str],
    excluded: Sequence[int],
    gripper_tokens: Optional[Sequence[str]] = None,
) -> List[int]:
    excluded_set = {int(i) for i in excluded}
    tokens = tuple(str(tok).lower() for tok in (gripper_tokens or ("finger", "grip", "claw", "j1", "j2", "prox", "dist")))
    return [
        int(idx)
        for idx, name in enumerate(names)
        if idx not in excluded_set and any(tok in str(name or "") for tok in tokens)
    ]


def _infer_generic_direction(name: str, left_sign: float, right_sign: float, generic_sign: float) -> float:
    lname = str(name or "").lower()
    if ("left" in lname) or lname.startswith("l_"):
        return float(left_sign)
    if ("right" in lname) or lname.startswith("r_"):
        return float(right_sign)
    return float(generic_sign)


def _topology_mode_override(xml_rel_path: str) -> Optional[str]:
    mode = _read_xml_custom_numeric(xml_rel_path, ("gripper_topology", "topology_mode"))
    if mode is None:
        return None
    return "single" if int(mode) == 0 else "bilateral"


def infer_gripper_topology(
    model,
    xml_rel_path: str,
    lift_actuator_idx: Optional[int] = None,
    fallback_gripper_idx: Optional[int] = None,
    gripper_tokens: Optional[Sequence[str]] = None,
) -> Optional[GripperTopology]:
    """Infer gripper actuator topology and direction mapping for runtime control."""

    try:
        nu = int(model.nu)
    except (AttributeError, TypeError, ValueError):
        return None

    names = [_actuator_name(model, idx).lower() for idx in range(nu)]
    excluded = {int(lift_actuator_idx)} if lift_actuator_idx is not None else set()
    mode_override = _topology_mode_override(xml_rel_path)

    left_candidates = [
        idx
        for idx, name in enumerate(names)
        if idx not in excluded and ("left" in name or name.startswith("l_"))
    ]
    right_candidates = [
        idx
        for idx, name in enumerate(names)
        if idx not in excluded and ("right" in name or name.startswith("r_"))
    ]

    if (mode_override != "single") and left_candidates and right_candidates:
        left_candidates = sorted(left_candidates, key=lambda i: _name_rank(names[i]))
        right_candidates = sorted(right_candidates, key=lambda i: _name_rank(names[i]))
        left_sign, right_sign = _default_side_signs(xml_rel_path)
        return BilateralTopology(
            left_indices=[int(i) for i in left_candidates],
            right_indices=[int(i) for i in right_candidates],
            left_dirs=[float(left_sign)] * len(left_candidates),
            right_dirs=[float(right_sign)] * len(right_candidates),
        )

    if mode_override != "single":
        gripper_like = _gripper_like_indices(names, excluded, gripper_tokens=gripper_tokens)
        if len(gripper_like) >= 2:
            ordered = sorted(gripper_like, key=lambda i: _name_rank(names[i]))
            left_sign, right_sign = _default_side_signs(xml_rel_path)
            generic_sign = _default_generic_sign(xml_rel_path)
            dirs = [
                _infer_generic_direction(names[idx], left_sign, right_sign, generic_sign)
                for idx in ordered
            ]
            return MultiActuatorTopology(
                actuator_indices=[int(i) for i in ordered],
                actuator_dirs=[float(v) for v in dirs],
            )

    if fallback_gripper_idx is not None:
        return SingleActuatorTopology(gripper_index=int(fallback_gripper_idx))

    fallback_tokens = tuple(str(tok).lower() for tok in (gripper_tokens or ("grip", "finger", "claw")))
    for idx, name in enumerate(names):
        if idx in excluded:
            continue
        if any(tok in name for tok in fallback_tokens):
            return SingleActuatorTopology(gripper_index=int(idx))

    if nu == 1:
        return SingleActuatorTopology(gripper_index=0)

    return None

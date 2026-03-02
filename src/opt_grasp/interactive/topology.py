from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union
import xml.etree.ElementTree as ET

import mujoco

from opt_grasp.config.settings import ASSETS_DIR


@dataclass(frozen=True)
class BilateralTopology:
    left_indices: List[int]
    right_indices: List[int]
    left_dirs: List[float]
    right_dirs: List[float]


@dataclass(frozen=True)
class SingleActuatorTopology:
    gripper_index: int


GripperTopology = Union[BilateralTopology, SingleActuatorTopology]


def _read_xml_custom_numeric(xml_rel_path: str, keys: Sequence[str]) -> Optional[float]:
    xml_path = ASSETS_DIR / str(xml_rel_path)
    if not Path(xml_path).exists():
        return None

    try:
        root = ET.parse(str(xml_path)).getroot()
    except Exception:
        return None

    custom_block = root.find("custom")
    if custom_block is None:
        return None

    key_set = {str(k).strip().lower() for k in keys}
    for numeric in custom_block.findall("numeric"):
        name = str(numeric.get("name") or "").strip().lower()
        if name not in key_set:
            continue
        data = str(numeric.get("data") or "").strip().split()
        if not data:
            continue
        try:
            return float(data[0])
        except Exception:
            continue
    return None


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
) -> Optional[GripperTopology]:
    try:
        nu = int(model.nu)
    except Exception:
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
        pincer_path = "pincer" in str(xml_rel_path).lower()
        active = [idx for idx in range(nu) if idx not in excluded]
        if pincer_path and len(active) >= 4:
            ordered = active[:4]
            left_sign, right_sign = _default_side_signs(xml_rel_path)
            return BilateralTopology(
                left_indices=[int(ordered[0]), int(ordered[1])],
                right_indices=[int(ordered[2]), int(ordered[3])],
                left_dirs=[float(left_sign), float(left_sign)],
                right_dirs=[float(right_sign), float(right_sign)],
            )

    if fallback_gripper_idx is not None:
        return SingleActuatorTopology(gripper_index=int(fallback_gripper_idx))

    for idx, name in enumerate(names):
        if idx in excluded:
            continue
        if "grip" in name or "finger" in name or "claw" in name:
            return SingleActuatorTopology(gripper_index=int(idx))

    if nu == 1:
        return SingleActuatorTopology(gripper_index=0)

    return None

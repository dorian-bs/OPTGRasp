from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import mujoco

from robot_grasp.config.settings import ASSETS_DIR
from robot_grasp.utils.xml_config import parse_xml_root


def _parse_ctrlrange(ctrlrange: str) -> Optional[Tuple[float, float]]:
    parts = str(ctrlrange or "").strip().split()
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


def _default_from_bounds(lo: float, hi: float) -> float:
    if lo <= 0.0 <= hi:
        return 0.0
    return 0.5 * (lo + hi)


def _is_lift_name(name: str, joint: str) -> bool:
    n = str(name or "").lower()
    j = str(joint or "").lower()
    tokens = ("lift", "elev", "height", "z")
    return any(t in n for t in tokens) or any(t in j for t in tokens)


def _spec_from_row(
    actuator_name: str,
    actuator_type: str,
    joint_name: str,
    lo: float,
    hi: float,
) -> Dict[str, object]:
    return {
        "actuator_name": str(actuator_name),
        "actuator_type": str(actuator_type),
        "joint_name": str(joint_name),
        "min_value": float(lo),
        "max_value": float(hi),
        "default_value": float(_default_from_bounds(float(lo), float(hi))),
        "is_lift": bool(_is_lift_name(actuator_name, joint_name)),
    }


def infer_model_actuator_controls(xml_rel_path: str) -> List[Dict[str, object]]:
    """
    Include-aware actuator schema inference.

    Loads the MuJoCo model from XML path, so `<include>` trees and compiled
    actuator metadata are resolved exactly as runtime will see them.
    """
    try:
        model = mujoco.MjModel.from_xml_path(str(ASSETS_DIR / str(xml_rel_path)))
    except Exception:
        return []

    specs: List[Dict[str, object]] = []
    try:
        nu = int(model.nu)
    except Exception:
        return []

    for idx in range(nu):
        try:
            actuator_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx) or f"actuator_{idx}"
        except Exception:
            actuator_name = f"actuator_{idx}"

        joint_name = ""
        try:
            trnadr = int(model.actuator_trnid[idx, 0])
            trntype = int(model.actuator_trntype[idx])
            if trntype == int(mujoco.mjtTrn.mjTRN_JOINT) and trnadr >= 0:
                jname = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, trnadr)
                if jname:
                    joint_name = str(jname)
        except Exception:
            joint_name = ""

        try:
            ctrl_lo = float(model.actuator_ctrlrange[idx, 0])
            ctrl_hi = float(model.actuator_ctrlrange[idx, 1])
        except Exception:
            ctrl_lo, ctrl_hi = -1.0, 1.0

        if ctrl_hi < ctrl_lo:
            ctrl_lo, ctrl_hi = ctrl_hi, ctrl_lo

        specs.append(
            _spec_from_row(
                actuator_name=actuator_name,
                actuator_type="compiled",
                joint_name=joint_name,
                lo=ctrl_lo,
                hi=ctrl_hi,
            )
        )

    return specs


def infer_xml_actuator_controls(xml_rel_path: str) -> List[Dict[str, object]]:
    """
    Builds an XML-defined control schema from the <actuator> section.

    Returns a list of dict specs with fields:
      - actuator_name: str
      - actuator_type: str
      - joint_name: str
      - min_value: float
      - max_value: float
      - default_value: float
      - is_lift: bool
    """
    root = parse_xml_root(xml_rel_path)
    if root is None:
        return []

    actuator_block = root.find("actuator")
    if actuator_block is None:
        return []

    specs: List[Dict[str, object]] = []
    for idx, actuator in enumerate(list(actuator_block)):
        actuator_type = str(actuator.tag or "").strip().lower()
        actuator_name = str(actuator.get("name") or f"actuator_{idx}").strip()
        joint_name = str(actuator.get("joint") or "").strip()

        ctrlrange = _parse_ctrlrange(actuator.get("ctrlrange", ""))
        if ctrlrange is None:
            ctrlrange = (-1.0, 1.0)

        lo, hi = float(ctrlrange[0]), float(ctrlrange[1])
        specs.append(
            _spec_from_row(
                actuator_name=actuator_name,
                actuator_type=actuator_type,
                joint_name=joint_name,
                lo=lo,
                hi=hi,
            )
        )

    return specs


def infer_runtime_actuator_controls(xml_rel_path: str) -> List[Dict[str, object]]:
    """
    Public actuator schema inference for UI/runtime.

    Priority:
      1) compiled MuJoCo model (include-aware)
      2) direct XML actuator parsing
    """
    model_specs = infer_model_actuator_controls(xml_rel_path)
    if model_specs:
        return model_specs
    return infer_xml_actuator_controls(xml_rel_path)

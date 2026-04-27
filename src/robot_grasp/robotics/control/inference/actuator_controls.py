"""Actuator control inference from MuJoCo models and raw XML.

Role in runtime architecture:
    Infers actuator names, types, control ranges, and lift semantics from
    compiled MuJoCo models (preferred) or raw XML (fallback). Used during
    environment setup to populate UI control widgets.
Key collaborators:
    - ``robot_grasp.config.paths`` (ASSETS_DIR for model compilation)
    - ``robot_grasp.config.xml.parser`` (XML root parsing fallback)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

import logging

import mujoco

# Capture FatalError at import time so ``except`` clauses below refer to the
# real exception class even when callers mock the ``mujoco`` module attribute
# in tests (otherwise the mocked attribute is a ``MagicMock`` and ``except``
# raises ``TypeError`` because the operand is not a class).
_MujocoFatalError = mujoco.FatalError

logger = logging.getLogger(__name__)

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.config.xml.parser import parse_xml_root


def _parse_ctrlrange(ctrlrange: str) -> tuple[float, float] | None:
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
) -> dict[str, object]:
    return {
        "actuator_name": str(actuator_name),
        "actuator_type": str(actuator_type),
        "joint_name": str(joint_name),
        "min_value": float(lo),
        "max_value": float(hi),
        "default_value": float(_default_from_bounds(float(lo), float(hi))),
        "is_lift": bool(_is_lift_name(actuator_name, joint_name)),
    }


def infer_model_actuator_controls(xml_rel_path: str) -> list[dict[str, object]]:
    """Infer actuator controls from compiled MuJoCo model metadata."""

    try:
        model = mujoco.MjModel.from_xml_path(str(ASSETS_DIR / str(xml_rel_path)))
    except (OSError, ValueError, RuntimeError, _MujocoFatalError):
        logger.warning("Failed to compile MuJoCo model from '%s'", xml_rel_path, exc_info=True)
        return []

    specs: list[dict[str, object]] = []
    try:
        nu = int(model.nu)
    except (AttributeError, TypeError, ValueError):
        logger.warning("Failed to read actuator count from model for '%s'", xml_rel_path, exc_info=True)
        return []

    for idx in range(nu):
        try:
            actuator_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx) or f"actuator_{idx}"
        except (RuntimeError, IndexError, ValueError):
            logger.debug("Could not resolve actuator name for index %d", idx, exc_info=True)
            actuator_name = f"actuator_{idx}"

        joint_name = ""
        try:
            trnadr = int(model.actuator_trnid[idx, 0])
            trntype = int(model.actuator_trntype[idx])
            if trntype == int(mujoco.mjtTrn.mjTRN_JOINT) and trnadr >= 0:
                jname = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, trnadr)
                if jname:
                    joint_name = str(jname)
        except (AttributeError, IndexError, RuntimeError, ValueError):
            logger.debug("Could not resolve joint name for actuator %d", idx, exc_info=True)
            joint_name = ""

        try:
            ctrl_lo = float(model.actuator_ctrlrange[idx, 0])
            ctrl_hi = float(model.actuator_ctrlrange[idx, 1])
        except (AttributeError, IndexError, TypeError, ValueError):
            logger.debug("Could not read ctrlrange for actuator %d, using defaults", idx, exc_info=True)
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


def infer_xml_actuator_controls(xml_rel_path: str) -> list[dict[str, object]]:
    """Infer actuator controls directly from raw XML when model compile is unavailable."""

    root = parse_xml_root(xml_rel_path)
    if root is None:
        return []

    actuator_block = root.find("actuator")
    if actuator_block is None:
        return []

    specs: list[dict[str, object]] = []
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


def infer_runtime_actuator_controls(xml_rel_path: str) -> list[dict[str, object]]:
    """Return runtime actuator control specs using model-first XML-fallback strategy."""

    model_specs = infer_model_actuator_controls(xml_rel_path)
    if model_specs:
        return model_specs
    return infer_xml_actuator_controls(xml_rel_path)


__all__ = [
    "infer_model_actuator_controls",
    "infer_xml_actuator_controls",
    "infer_runtime_actuator_controls",
]

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

from opt_grasp.config.settings import ASSETS_DIR


def _parse_ctrlrange(ctrlrange: str) -> Optional[Tuple[float, float]]:
    if not ctrlrange:
        return None
    parts = str(ctrlrange).strip().split()
    if len(parts) < 2:
        return None
    try:
        lo = float(parts[0])
        hi = float(parts[1])
    except Exception:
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
    xml_path = Path(ASSETS_DIR) / str(xml_rel_path)
    if not xml_path.exists():
        return None

    try:
        root = ET.parse(str(xml_path)).getroot()
    except Exception:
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


def infer_lift_target_bounds(xml_rel_path: str, default_bounds=(-0.15, 0.10)) -> Tuple[float, float]:
    ctrl = infer_position_actuator_ctrlrange(
        xml_rel_path=xml_rel_path,
        actuator_tokens=("lift",),
        joint_tokens=("lift",),
    )
    if ctrl is None:
        return float(default_bounds[0]), float(default_bounds[1])
    return float(ctrl[0]), float(ctrl[1])


def _read_custom_numeric(root, key: str) -> Optional[float]:
    custom_block = root.find("custom")
    if custom_block is None:
        return None
    k = str(key).strip().lower()
    for numeric in custom_block.findall("numeric"):
        name = str(numeric.get("name") or "").strip().lower()
        if name != k:
            continue
        data = str(numeric.get("data") or "").strip().split()
        if not data:
            continue
        try:
            return float(data[0])
        except Exception:
            return None
    return None


def infer_pid_gain_bounds(xml_rel_path: str) -> Dict[str, Tuple[float, float]]:
    """
    Returns setup-aware PID slider ranges with optional XML custom overrides.

    Supported XML custom numeric keys:
      - pid_kp_min, pid_kp_max
      - pid_ki_min, pid_ki_max
      - pid_kd_min, pid_kd_max
    """
    xml_rel = str(xml_rel_path or "").lower()
    bounds = {
        "kp": (0.0, 0.5),
        "ki": (0.0, 0.2),
        "kd": (0.0, 0.1),
    }

    if "hanging" in xml_rel:
        bounds = {
            "kp": (0.0, 0.15),
            "ki": (0.0, 0.05),
            "kd": (0.0, 0.05),
        }
    elif "balanced" in xml_rel:
        bounds = {
            "kp": (0.0, 0.25),
            "ki": (0.0, 0.08),
            "kd": (0.0, 0.06),
        }
    elif "lifting" in xml_rel:
        bounds = {
            "kp": (0.0, 0.30),
            "ki": (0.0, 0.10),
            "kd": (0.0, 0.08),
        }

    xml_path = Path(ASSETS_DIR) / str(xml_rel_path)
    if not xml_path.exists():
        return bounds

    try:
        root = ET.parse(str(xml_path)).getroot()
    except Exception:
        return bounds

    for gain_key in ("kp", "ki", "kd"):
        lo = _read_custom_numeric(root, f"pid_{gain_key}_min")
        hi = _read_custom_numeric(root, f"pid_{gain_key}_max")
        def_lo, def_hi = bounds[gain_key]
        lo = def_lo if lo is None else float(lo)
        hi = def_hi if hi is None else float(hi)
        if hi <= lo:
            hi = lo + max(1e-6, 0.1 * max(abs(lo), 1.0))
        bounds[gain_key] = (lo, hi)

    return bounds

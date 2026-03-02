from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable, Optional, Tuple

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

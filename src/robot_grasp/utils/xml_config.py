from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Optional
import xml.etree.ElementTree as ET

from robot_grasp.config.settings import ASSETS_DIR


def asset_xml_path(xml_rel_path: str) -> Path:
    return Path(ASSETS_DIR) / str(xml_rel_path)


def parse_xml_root(xml_rel_path: str):
    xml_path = asset_xml_path(xml_rel_path)
    if not xml_path.exists():
        return None
    try:
        return ET.parse(str(xml_path)).getroot()
    except (ET.ParseError, OSError, TypeError, ValueError):
        return None


def read_custom_numerics(root) -> Dict[str, float]:
    custom_block = root.find("custom") if root is not None else None
    if custom_block is None:
        return {}

    values: Dict[str, float] = {}
    for numeric in custom_block.findall("numeric"):
        key = str(numeric.get("name") or "").strip().lower()
        data = str(numeric.get("data") or "").strip().split()
        if not key or not data:
            continue
        try:
            values[key] = float(data[0])
        except (TypeError, ValueError):
            continue
    return values


def read_custom_numeric(xml_rel_path: str, keys: Iterable[str]) -> Optional[float]:
    root = parse_xml_root(xml_rel_path)
    if root is None:
        return None

    values = read_custom_numerics(root)
    for key in keys:
        normalized = str(key).strip().lower()
        if normalized in values:
            return float(values[normalized])
    return None

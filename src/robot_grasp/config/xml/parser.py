"""Runtime module for robot_grasp.config.xml.parser.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Optional
import xml.etree.ElementTree as ET

from robot_grasp.config.paths import ASSETS_DIR


def asset_xml_path(xml_rel_path: str) -> Path:
    """Return absolute filesystem path for an asset-relative XML path."""

    return Path(ASSETS_DIR) / str(xml_rel_path)


def parse_xml_root(xml_rel_path: str):
    """Parse XML root from asset-relative path, returning None on failure."""

    xml_path = asset_xml_path(xml_rel_path)
    if not xml_path.exists():
        return None
    try:
        return ET.parse(str(xml_path)).getroot()
    except (ET.ParseError, OSError, TypeError, ValueError):
        return None


def read_custom_numerics(root) -> Dict[str, float]:
    """Read `<custom><numeric>` values from parsed MuJoCo XML root."""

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
    """Read first matching custom numeric value for a list of candidate keys."""

    normalized_keys = [str(key).strip().lower() for key in keys if str(key).strip()]
    if not normalized_keys:
        return None

    root = parse_xml_root(xml_rel_path)
    if root is None:
        return None

    values = read_custom_numerics(root)
    for key in normalized_keys:
        if key in values:
            return float(values[key])
    return None
